#!/usr/bin/env python3
"""Gaia node. Every board runs this same program.
Periodic tasks run by a cooperative scheduler, all in one thread.
The node exchanges a state message with the neighbours listed in NEIGHBORS
and computes by itself dist, alert and escape_to. main.py sends the sensor 
reading to SENSOR_PORT and gets this node's state back in the same exchange.
"""

import json
import math
import os
import select
import socket
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sensing_ml.model import anomaly_score, get_params, merge_params

# variables
NODE_ID = int(os.environ.get("NODE_ID", 1))
NEIGHBORS = {int(x) for x in os.environ.get("NEIGHBORS", "2").replace(" ", "").split(",") if x} # uses 2 by default
MODE = os.environ.get("MODE", "broadcast").lower() # broadcast or unicast
AGREE_MIN = int(os.environ.get("AGREE_MIN", 1)) # number of neighbors needed for consent
PORT = 5200 + NODE_ID if MODE == "unicast" else 5005
SENSOR_PORT = 5100 + NODE_ID if MODE == "unicast" else 5006
BROADCAST = "255.255.255.255"
BASE_PERIOD = 500
ROUND_PERIOD = 500
STATE_PERIOD = 1000
PARAM_PERIOD = 15000    # 15s
TIMEOUT = 4.0           # 4s
SENSOR_TTL = 5.0        # 5s
ON_THRESHOLD = 0.7      # anomaly above which a node is a hazard source
OFF_THRESHOLD = 0.4     # anomaly below which an alert can clear
UNKNOWN = 99
BOOT = "%04x" % (os.getpid() & 0xFFFF)
ALERT_OFF, ALERT_ON = "ALERT_OFF", "ALERT_ON"   # states of the alert

# shared states
state = {"anomaly": 0.0, "dist": UNKNOWN, "via": None, "alert": False, "escape_to": None}
table = {}                                      # last valid message, time heard
peers = {}                                      # mu, sigma, n
reading = {"value": None, "at": 0.0}            # last reading from main.py
scored = {"at": None, "a": 0.0}                 # last reading scored
clash = {"said": False}
fake = {"anomaly": float(os.environ.get("ANOMALY", 0.0))}
running = {"on": True}

class Task:
    def __init__(self, period):
        self.period = period
        self.elapsed = period

    def update_and_check(self, base):
        self.elapsed += base
        if self.elapsed >= self.period:
            self.elapsed = 0
            return True
        return False

    def tick(self):
        raise NotImplementedError   # needs to be implemented by every object

class Scheduler:
    def __init__(self, base, handlers):
        self.base, self.handlers, self.tasks = base, handlers, []

    def add(self, task):
        self.tasks.append(task)

    def run(self):
        deadline = time.monotonic()
        while running["on"]:
            deadline += self.base / 1000.0
            while True:
                left = deadline - time.monotonic()

                if left <= 0:
                    break
                
                ready, _, _ = select.select(list(self.handlers), [], [], left)  # waits for the handlers list to be ready or until left expires

                for s in ready:
                    self.handlers[s](s)

            for task in self.tasks:
                if task.update_and_check(self.base):
                    task.tick()

# event handlers
def clean_reading(d):
    """Cleans temp and hum readings"""
    if not isinstance(d, dict):
        return None
    
    try:
        r = {"temp": float(d["temp"]), "hum": float(d.get("hum", 0.0))} # if the humidity is missing it becomes 0
    except (KeyError, TypeError, ValueError):
        return None
    
    return r if all(math.isfinite(v) for v in r.values()) else None # discards infinite or undefined values

def on_sensor_request(s):
    """Receives temp and hum and answers with this node state"""
    try:
        data, addr = s.recvfrom(1024)   # reads 1024 bytes
        r = clean_reading(json.loads(data))
    except (ValueError, OSError):
        return
    
    if r is not None:
        reading["value"], reading["at"] = r, time.time()

    reply = {"id": NODE_ID, "dist": state["dist"], "alert": state["alert"], "escape_to": state["escape_to"],
              "via": state["via"], "anomaly": round(state["anomaly"], 3)} # uses 3 as default anomaly
    
    try:
        s.sendto(json.dumps(reply).encode(), addr)
    except OSError:
        pass

def valid_message(m):
    """Validates a neighbour's state message"""
    if not isinstance(m, dict):
        return None
    
    mid, dist, anomaly, alert = m.get("id"), m.get("dist", UNKNOWN), m.get("anomaly", 0.0), m.get("alert", False)

    if isinstance(mid, bool) or not isinstance(mid, int) or mid < 0:    # invalid message id
        return None
    
    if isinstance(dist, bool) or not isinstance(dist, int) or not 0 <= dist <= UNKNOWN: # invalid distance
        return None
    
    if (isinstance(anomaly, bool) or not isinstance(anomaly, (int, float)) or not math.isfinite(anomaly) or not 0.0 <= anomaly <= 1.0): # invalid anomaly
        return None
    
    if not isinstance(alert, bool): # invalid alert
        return None
    
    for key in ("via", "escape_to"):
        v = m.get(key)

        if v is not None and (isinstance(v, bool) or not isinstance(v, int)):   # invalid via or escape_to
            return None
        
    m["dist"] = dist    # if distance is present it's the same value, if not inserts a valid one
    return m

def on_neighbour_message(s):
    """"Receives a message from a neighbour"""
    try:
        data, _ = s.recvfrom(2048)
        m = valid_message(json.loads(data))
    except (ValueError, OSError):
        return
    
    if m is None:
        return
    
    mid = m["id"]

    if mid == NODE_ID:  # the node received the message from itself or from a node with the same id
        if m.get("boot") not in (BOOT, None) and not clash["said"]:
            clash["said"] = True
            print("WARNING: another node is using NODE_ID=%d: the distances cannot be trusted until each board has its own id." % NODE_ID, flush=True)
        return
    
    if mid not in NEIGHBORS:    # happens in a broadcast communication
        return
    
    table[mid] = (m, time.time())

    try:
        mu, sigma, n = float(m["mu"]), float(m["sigma"]), int(m["n"])   # checks if thery are present in the message
    except (KeyError, TypeError, ValueError):
        return
    
    if math.isfinite(mu) and math.isfinite(sigma) and sigma >= 0 and n >= 0:
        peers[mid] = {"mu": mu, "sigma": sigma, "n": n}

# tasks
def alive_neighbours():
    """Messages of the neighbours heard within TIMEOUT remain, the others are dropped"""
    now = time.time()

    for nid in [nid for nid, (_, t) in table.items() if now - t >= TIMEOUT]:    # only keeps id and timestamp
        del table[nid]  # deletes the neighbor
        peers.pop(nid, None)

    return [m for m, _ in table.values()]   # returns the messages of the alive neighbors

def get_anomaly():
    """Computes the model score of the latest reading"""
    r, at = reading["value"], reading["at"]

    if r is None or time.time() - at >= SENSOR_TTL: # no data or old data, uses simulated ones
        return fake["anomaly"]

    if at == scored["at"]:  # no need to compute the same score twice
        return scored["a"]
    
    try:
        a = float(anomaly_score(r)) # from model.py

        if not math.isfinite(a):
            raise ValueError("anomaly_score returned %r" % (a,))
        
    except Exception as e:
        print("model error, using the simulated anomaly:", e)
        return fake["anomaly"]
    
    scored["at"], scored["a"] = at, max(0.0, min(1.0, a))   # force anomaly between 0 and 1
    return scored["a"]

class RoundTask(Task):
    """One round of the computation in the following order: anomaly, gradient, alert FSM, escape direction"""

    def __init__(self, period):
        super().__init__(period)
        self.alert = ALERT_OFF

    def tick(self):
        state["anomaly"] = get_anomaly()
        nb = alive_neighbours()
        if state["anomaly"] > ON_THRESHOLD:
            state["dist"], state["via"] = 0, None   # 0 = I am the hazard
        else:
            offers = [m for m in nb if m.get("via") != NODE_ID and m["dist"] < UNKNOWN] # valid escapes are not via myself and at a reachable distance

            if offers:
                best = min(offers, key=lambda m: m["dist"])
                state["dist"], state["via"] = min(best["dist"] + 1, UNKNOWN), best["id"]    # if distance + 1 exceeds 99 use unknown 
            else:
                state["dist"], state["via"] = UNKNOWN, None

        agreeing = sum(1 for m in nb if m.get("anomaly", 0.0) > ON_THRESHOLD)   # number of neighbors in anomaly state

        if self.alert == ALERT_OFF:
            if state["anomaly"] > ON_THRESHOLD and agreeing >= AGREE_MIN:
                self.alert = ALERT_ON
        elif state["anomaly"] < OFF_THRESHOLD and agreeing == 0:    # turns the alert off only if the anomaly went under OFF_THRESHOLD and no neighbors are in anomaly
            self.alert = ALERT_OFF

        state["alert"] = self.alert == ALERT_ON

        known = [m for m in nb if m["dist"] < UNKNOWN]
        far = max(known, key=lambda m: m["dist"]) if known else None    # get the node at a known distance further from the hazard
        state["escape_to"] = far["id"] if far and far["dist"] > state["dist"] else None # check that the far node is further from the hazard than me (state)

class StateTask(Task):
    """Send this node state to the neighbours and print the status"""

    def __init__(self, period, sock):
        super().__init__(period)
        self.sock, self.sent, self.t0 = sock, 0, time.time()

    def tick(self):
        msg = {"id": NODE_ID, "boot": BOOT, **state, "ts": time.time()} # places state into msg

        if self.sent % (PARAM_PERIOD // STATE_PERIOD) == 0: # send model params once every PARAM_PERIOD ms
            msg.update(get_params(share=True))  # from main.py

        self.sent += 1
        data = json.dumps(msg).encode()

        if MODE == "unicast":
            destinations = [("127.0.0.1", 5200 + nid) for nid in sorted(NEIGHBORS)]
        else:
            destinations = [(BROADCAST, PORT)]

        for dest in destinations:
            try:
                self.sock.sendto(data, dest)
            except OSError as e:
                print("send failed to", dest, ":", e)

        print(status_line(self.t0), flush=True)

class ParamTask(Task):
    """Merge the statistics of the alive neighbours"""

    def tick(self):
        alive = {m["id"] for m in alive_neighbours()}
        others = [p for nid, p in peers.items() if nid in alive]    # keeps the stats p of the alive neighbors

        if others:
            try:
                merge_params(others)    # from main.py
            except Exception as e:
                print("merge_params failed:", e)

# simulation and log
def key_loop():
    """manages commands"""
    for line in sys.stdin:
        cmd = line.strip().lower()

        if cmd == "a":
            fake["anomaly"] = 0.0 if fake["anomaly"] > ON_THRESHOLD else 1.0    # triggers an anomaly, only if not already triggered
        elif cmd == "q":
            running["on"] = False   # quits the simulation
            return
        else:
            try:
                fake["anomaly"] = max(0.0, min(1.0, float(cmd)))    # sets the anomaly to the prompted number
            except ValueError:
                print("commands: a = toggle anomaly, 0-1 = set anomaly, q = quit")

def status_line(t0):
    now = time.time()
    parts = ["%d d=%s a=%.2f age=%.1fs%s" % (nid, m["dist"], m.get("anomaly", 0.0), now - t," ALERT" if m.get("alert") else "") for nid, (m, t) in sorted(table.items())]
    return "[%6.1fs] id=%d anom=%.2f dist=%-2d via=%-4s alert=%-3s esc=%-4s | %s" % (
        now - t0, NODE_ID, state["anomaly"], state["dist"], state["via"], "ON" if state["alert"] else "off", state["escape_to"], "  ".join(parts) if parts else "(no alive neighbour)")

def main():
    net_in = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    if MODE != "unicast":
        net_in.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    try:
        net_in.bind(("", PORT))
    except OSError as e:
        sys.exit("cannot listen on port %d: %s" % (PORT, e))

    # socket bindings
    net_out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    net_out.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    handlers = {net_in: on_neighbour_message}
    sensor = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    # assign handlers
    try:
        sensor.bind(("", SENSOR_PORT))
        handlers[sensor] = on_sensor_request
    except OSError as e:
        print("sensor port %d unavailable: %s" % (SENSOR_PORT, e), flush=True)

    # schedule tasks
    threading.Thread(target=key_loop, daemon=True).start()
    scheduler = Scheduler(BASE_PERIOD, handlers)
    scheduler.add(RoundTask(ROUND_PERIOD))
    scheduler.add(ParamTask(PARAM_PERIOD))
    scheduler.add(StateTask(STATE_PERIOD, net_out))

    print("node %d  mode=%s port=%d neighbours=%s  sensor port=%d" % (NODE_ID, MODE, PORT, sorted(NEIGHBORS), SENSOR_PORT), flush=True)
    scheduler.run()

if __name__ == "__main__":
    main()