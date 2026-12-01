#!/usr/bin/env python3
"""Run a local simulation. Every node is node.py, in unicast on 127.0.0.1, in a line 1-2-3"""

import argparse
import os
import re
import subprocess
import sys
import threading
import time

NODE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "node.py")
NODES = 3
STATUS = re.compile(r"id=(\d+)\s+anom=([\d.]+)\s+dist=(\d+)\s+via=\S+\s+alert=(\S+)")   # regex to read nodes data

class Field:
    def __init__(self, hot=()):
        self.hot = set(hot) # nodes that start in anomaly
        self.procs = {}
        self.last = {}  # last parsed status line
        self.lock = threading.Lock()    # one reader thread per node

    def start(self, nid):
        env = dict(os.environ, PYTHONUNBUFFERED="1", MODE="unicast", NODE_ID=str(nid),
                    NEIGHBORS=",".join(str(n) for n in (nid - 1, nid + 1) if 1 <= n <= NODES),
                    ANOMALY="1" if nid in self.hot else "0")    # gets the env variables and replaces them with the right values
        p = subprocess.Popen([sys.executable, NODE], env=env, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, bufsize=1)   # starts the node process
        self.procs[nid] = p
        threading.Thread(target=self._read, args=(nid, p), daemon=True).start() # starts the reading thread

    def _read(self, nid, p):
        """Reads data from the node process"""
        for line in p.stdout:
            m = STATUS.search(line)
            if m:
                with self.lock:
                    self.last[nid] = {"anomaly": float(m.group(2)), "dist": int(m.group(3)), "alert": m.group(4) == "ON"}

    def say(self, nid, text):
        """Allows to write a command on the node console"""
        p = self.procs.get(nid)
        if p and p.poll() is None:      # checks if the node is still running
            try:
                p.stdin.write(text + "\n")
                p.stdin.flush()
            except OSError:
                pass

    def kill(self, nid):
        p = self.procs.pop(nid, None)
        if p:
            p.kill()
            p.wait(timeout=5)
        with self.lock:
            self.last.pop(nid, None)

    def stop(self):
        for nid in list(self.procs):
            self.say(nid, "q")
        time.sleep(0.4)
        for nid in list(self.procs):
            self.kill(nid)

    def show(self, label):
        with self.lock:
            s = dict(self.last)
        print("%-26s %s" % (label, "  ".join("%d:[d=%-2s a=%.2f%s]" % (nid, s[nid]["dist"], s[nid]["anomaly"]," ALERT" if s[nid]["alert"] else "")
            for nid in sorted(s)) or "(no node reporting)"), flush=True)
        return s

# scenarios, format: printed string, actions to run, seconds to wait, controls to run after with their message
def gradient_from_1(s):
    return all(s[n]["dist"] == n - 1 for n in s if n > 1)   # each node in a line should have a gradient of n - 1 if the anomaly is on the first node

def no_alert(s):
    return not any(v["alert"] for v in s.values())

STARTED = ("started", [], 4, [])
HEAT_1 = ("node 1 in anomaly", [("say", 1, "a")], 4, [
    ("node 1 is the source", lambda s: s[1]["dist"] == 0),
    ("the gradient counts the hops away from it", gradient_from_1),
    ("no consensus alert", no_alert)])
KILL_2 = ("node 2 killed", [("kill", 2)], 7, [
    ("the far side loses its path and says 99",
     lambda s: all(s[n]["dist"] == 99 for n in s if n > 2)),
    ("the source is unaffected", lambda s: s[1]["dist"] == 0)])

SCENARIOS = {
    "nominal": [("started", [], 4, [
                                        ("a quiet field reports 99 everywhere", lambda s: all(v["dist"] == 99 for v in s.values())), 
                                        ("nobody raises an alert", no_alert)
                                    ]
                )],
    "alert": [STARTED, HEAT_1],
    "consensus": [STARTED, ("nodes 1 and 2 in anomaly", [("say", 1, "a"), ("say", 2, "a")], 5,
                                [
                                    ("both sources raise the consensus alert", lambda s: s[1]["alert"] and s[2]["alert"]),
                                    ("nodes that are not in anomaly don't", lambda s: not any(s[n]["alert"] for n in s if n > 2))
                                ] 
                            ),
                            ("both cooled down", [("say", 1, "0"), ("say", 2, "0")], 6, [
                                    ("the alert clears once the anomaly is gone", no_alert)
                                ]
                            )
                    ],
    "failure": [STARTED, HEAT_1, KILL_2],
    "rejoin": [STARTED, HEAT_1, KILL_2, ("node 2 back", [("start", 2)], 7, [("the field heals by itself", gradient_from_1)])],
    "coldstart": [("started with node 1 hot", [], 4, [
            ("the node that booted hot is the source", lambda s: s[1]["dist"] == 0),
            ("the others find their distance without any warm up", gradient_from_1)
        ])],
}

def run(name):
    """Runs the above scenarios"""
    field = Field(hot=(1,) if name == "coldstart" else ())  # the node 1 starts with an anomaly if in coldstart
    failures = []
    print("scenario %s, %d nodes in a line, unicast on 127.0.0.1\n" % (name, NODES))

    try:
        for nid in range(1, NODES + 1):
            field.start(nid)

        for label, actions, seconds, checks in SCENARIOS[name]:
            for action, nid, *args in actions:
                getattr(field, action)(nid, *args)  # gets the needed method and calls it with args

            time.sleep(seconds)
            s = field.show(label)

            for message, check in checks:
                try:
                    ok = check(s)
                except KeyError:
                    ok = False

                print("   %s %s" % ("OK  " if ok else "FAIL", message), flush=True)
                if not ok:
                    failures.append(message)
    finally:
        field.stop()

    print()

    if failures:
        print("FAILED: %d check(s)" % len(failures))
        for f in failures:
            print("  -", f)
        return 1

    print("all checks passed")
    return 0

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter) # reads the arguments
    ap.add_argument("--scenario", choices=SCENARIOS, default="alert")   # adds the possible scenarios
    sys.exit(run(ap.parse_args().scenario)) #runs the scenario