"""Once a second it reads the sensor from the MCU, sends the reading to node.py
via UDP and passes the node answer to the MCU"""

import json
import math
import os
import socket
import time

from arduino.app_utils import App, Bridge

NODE = ("127.0.0.1", 5006)  # node.py runs on the same board
PERIOD = 1.0                # s
UNKNOWN = 99
TEMP_OFFSET = float(os.environ.get("TEMP_OFFSET", "0") or 0)    # difference in °C between the neighbouring sensors

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.settimeout(0.5)

def read_sensor():
    """Reads temp and hum from the MCU"""
    try:
        temp, hum = float(Bridge.call("read_temp")), float(Bridge.call("read_hum")) # Bridge call, needed for MCU<->MPU communication
    except Exception as e:
        print("read failed:", e, flush=True)
        return {}

    if not (math.isfinite(temp) and math.isfinite(hum)):
        return {}

    return {"temp": temp + TEMP_OFFSET, "hum": hum}

def escape_direction(reply):
    """-1 left, +1 right, 0 none. Escaping to a higher id means going right"""
    me, esc, via = reply.get("id"), reply.get("escape_to"), reply.get("via")

    if not isinstance(me, int) or reply.get("dist", UNKNOWN) >= UNKNOWN:    # if the distance is unknown stay still
        return 0

    if isinstance(esc, int) and esc != me:  # toward the safest neighbour
        return 1 if esc > me else -1

    if isinstance(via, int) and via != me:  # reached the end of the line, step away
        return -1 if via > me else 1
    return 0

def ask_node(reading):
    """Ask node.py for its state"""
    try:
        sock.sendto(json.dumps(reading).encode(), NODE)
        reply = json.loads(sock.recv(1024))
        return int(reply["dist"]), escape_direction(reply), bool(reply["alert"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        print("no answer from node.py:", e, flush=True)
        return None

def loop():
    start = time.time()
    reading = read_sensor()
    state = ask_node(reading)
    if state:
        try:
            Bridge.call("show_state", *state)
            print("temp=%s  dist=%d dir=%+d alert=%s" % ((reading.get("temp"),) + state), flush=True)
        except Exception as e:
            print("show_state failed:", e, flush=True)

    time.sleep(max(0.0, PERIOD - (time.time() - start)))

App.run(user_loop=loop) # Arduino app lab function to start the app