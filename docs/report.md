### Embedded Systems and IoT - ISI LT - a.y. 2025/2026

## Gaia: a network of nodes for detecting thermal anomalies

Each node is an Arduino UNO Q with a temperature sensor. Nodes only talk to their neighbours, with no server. Each one computes how far it is from the hazard using the gradient, raises an alert only if a neighbour agrees and shows on the LED matrix which way to move away.

### Arduino UNO Q

Arduino UNO Q has two processors:

- **MPU** (Qualcomm Dragonwing QRB2210, quad-core Arm Cortex-A53 at 2 GHz, 2 or 4 GB of RAM): runs Debian Linux, so Python programs, Wi-Fi and various services.
- **MCU** (STM32U585, Arm Cortex-M33 at 160 MHz): runs the sketch and handles pins, the I2C bus, two of the RGB LEDs and the built-in 8×13 LED matrix. It is programmed like a classic Arduino.

The two processors communicate through the Bridge, an RPC library. The sketch registers functions with `Bridge.provide()` and the Linux side calls them with `Bridge.call()`. Sketch and Python code are developed together in Arduino App Lab, which runs the Python part in a Docker container. For this project the Python code was run outside the container by connecting to the board via ssh, because direct access to the network interfaces was needed, which is not possible inside a container.

The project is split between the two processors:

- **MCU**: sensor, LEDs, matrix, task-based architecture and synchronous FSMs
- **MPU**: network, anomaly model and distributed computation, in Python

The diagram summarises how the two parts are connected through the Bridge:

![how it works](Gaia_structure.png)

---

## 1. MCU

### Proposed solution

I designed the sketch with a task-based architecture and synchronous FSMs. An abstract Task class with init(period) and tick(), and a Scheduler that at every period calls the tasks whose period has expired. Tasks communicate only through a shared state (SystemState). The Linux side writes into this state through the Bridge callbacks, which are the event-driven part of the system (see Bridge).

![FSM](gaia_FSM.png)

The Sense and Supervisor FSMs produce shared variables that other FSMs read:
- Sense produces temp, hum and valid, read by Supervisor and by the Bridge
- The Bridge produces net (dist, dir and alert) and lastContact, read by Supervisor, Matrix and Led
- Supervisor produces mode, read by Matrix and Led

Contact corresponds to `now - lastContact < 5 s`.

Details for each FSM:

- **Sense**: reads temperature and humidity from the Modulino Thermo (HS3003 over I2C) and produces temp, hum and valid. A reading is not valid (!ok) if the sensor does not respond or if the value is not finite or is outside the sensor range (from -40 to 125 °C). In SN0 every valid reading updates the values and resets the errors counter, an invalid reading increments it. At the third invalid reading in a row the task enters SN1, which indicates a faulty sensor, and sets valid = false. A valid reading brings it back to SN0. The period is 500 ms because the MPU asks for the reading once per second, so sampling at half that period guarantees that the returned value is at most 500 ms old.

- **Supervisor**: decides whether the node works in the network or on its own, and produces the mode variable. It starts in SV0 (mode = FAILSAFE_QUIET) and until the MPU communicates the MCU knows nothing about the network. Every show_state() call updates lastContact. If the contact is recent the task moves to SV1 (mode = NETWORK) and the node shows the state computed by the network. If no contact arrives for 5 s it goes back to SV0. In SV0 Supervisor raises the alert on its own: it enters SV2 (mode = FAILSAFE_ALARM) above 45 °C and leaves it below 40 °C. This only happens when the MPU is stuck or still booting. In SV2 an invalid reading does not turn off the alarm, so the node stays in alarm in case of a fault. If in SV2 the contact with the MPU comes back, it returns to SV1. The period is 500 ms so the 5s timeout is detected when between 5 and 5.5s have passed.

- **Matrix**: draws the board's 8×13 LED matrix and reads mode and net. In MX0 the node is not in the network and the matrix shows an "X". In MX2 the whole matrix blinks. In MX1 the node is in the network and matrix.drawNet(net) draws a figure that depends on the values of net (if alert = true then dist = 0):

  | Condition | Figure drawn |
  | --- | --- |
  | dir = 0 and dist > 0 | Two dots in the centre (no hazard) |
  | dir ≠ 0 and dist > 0 | Arrows scrolling towards the escape direction |
  | dir ≠ 0 and dist = 0 | Scrolling arrows and blinking border (the hazard is on the node) |
  | dir = 0 and dist = 0 | The whole matrix blinks (the hazard is on the node and there are no safe neighbours) |

    The tick counter advances the animation. The period is 150 ms, the arrows complete a cycle in 6 ticks (900 ms) and the border blinks every 2 ticks (300 ms).

- **Led**: drives the board's two RGB LEDs by reading mode and net. In L0 the node is not in the network and the LEDs are white. In L2 it is in local alarm and the red LED toggles at every tick. In L1 the node is in the network and the colour changes according to the value of net, as follows:

  | colour | Condition |
  | --- | --- |
  | Red | dist = 0 or alert (this node is the hazard) |
  | Amber | dist = 1 (1 hop from the hazard) |
  | Green | dist between 2 and 98 (hazard far away) |
  | Blue | dist = 99 (no known hazard) |

    The period is 250 ms to get a 2 Hz blink (250ms × 2 = 0.5s). led.set() writes to the pins only when the colour changes.

- **Scheduler**: runs the tasks with a timer. The base period is 50 ms, which is the the GCD of the periods (500, 500, 150, 250).

### Bridge

The MPU (Linux side) calls three functions of the sketch. They are callbacks that arrive asynchronously with respect to the scheduler, so they are designed according to the event-driven model. They never touch the I2C bus or the matrix, they only read or write SystemState and terminate in bounded time.

| Function | What it does |
| --- | --- |
| float read_temp() | Returns the last temperature read by Sense, or NaN if valid = false |
| float read_hum() | Same as above for humidity |
| show_state(dist, dir, alert) | Stores the state computed by the network and updates lastContact |

### Shared state and race condition handling

```cpp
struct NetState {           // written by show_state()
    int  dist;              // 0 = hazard here, between 1 and 98 = hops, 99 = no known hazard
    int  dir;               // -1 left, 0 none, +1 right
    bool alert;             // alert
};

struct SystemState {
    float temp, hum;
    bool valid;
    unsigned long lastContact;
    NetState net;
    Mode mode;              // Supervisor: NETWORK, FAILSAFE_QUIET, FAILSAFE_ALARM
};
```

dist, dir and alert must be read together. The callback writes the whole NetState inside a short critical section. Matrix, Led and Supervisor copy NetState and lastContact at the beginning of their tick() (also in a critical section) and then work on the copy.

## 2. MPU

On the Linux side the code is in Python, split into four files. The first three run on the board, sim.py is used to test the network on a laptop.

| File | Runs in | Role |
| --- | --- | --- |
| `app_lab/gaia/python/main.py` | Board, as a service | Connects the MCU to node.py |
| `aggregate/node.py` | Board, as a service | Distributed node |
| `sensing_ml/model.py` | Imported by node.py | Anomaly model |
| `aggregate/sim.py` | PC | Simulation of the nodes |

### Architecture

On the Linux side of each board main.py and node.py run as two processes, started as systemd services at boot and restarted if they terminate. They communicate over `127.0.0.1`, UDP port 5006, with a request/response exchange once per second.

![Communication between nodes](Gaia_communication.png)

### main.py

It is the Arduino app, the only process that uses the Bridge, and it runs once per second. At each iteration:

1. `read_sensor()` calls `read_temp` and `read_hum` of the sketch through the Bridge and adds `TEMP_OFFSET` (calibration correction). If the value is NaN (broken sensor) the reading is empty.
2. `ask_node()` sends the reading to node.py and waits for the reply for at most 0.5s.
3. `escape_direction()` computes the escape direction (-1, 0, +1) from the reply. The boards are in a line with ids increasing from left to right, so escaping towards a higher id means going right:
   - if escape_to is a neighbour the arrow points towards it
   - if there is no safer neighbour it points away from via (the neighbour the hazard comes from)
   - if the distance is unknown (99) there is no direction
4. Calls `show_state(dist, dir, alert)` on the sketch.

### node.py

It's the same file on all boards, configured with environment variables:

| Variable | Default | Meaning |
| --- | --- | --- |
| NODE_ID | 1 | Node id, increasing from left to right |
| NEIGHBORS | 2 | Neighbours id |
| MODE | broadcast | broadcast on the board, unicast in simulation |
| ANOMALY | 0 | Initial simulated anomaly |

#### Tasks and Scheduler

node.py uses the same architecture as the sketch: a Task class with a period and tick(), and a cooperative Scheduler with a base period of 500ms, the GCD of the periods (500, 1000, 15000). Between one tick and the next the Scheduler waits on the two sockets (select) and when a message arrives calls its handler.

![node.py FSM](node_FSM.png)

Tasks:
- **Round**: Computes the anomaly from the latest reading, then one round of the distributed computation: gradient, alert FSM and escape route, period 500ms in order to react to the state (period 1s).
- **Param**: Merges the statistics of the alive neighbours into the local model, period 15s
- **State**: Sends the state to the neighbours (one in 15 also carries mu, sigma and n) and prints the log line, period 1s

Events:
- **Neighbour message**:  Validates a neighbour's state (received via UPD 5005) and updates the neighbour table, done in 
on_neighbour_message()
- **Reading arrives**: Stores the reading (received via UDP 5006) and replies with the state of the node, done in on_sensor_request()

Tasks and handlers all run in the same thread so the state of the node needs no locks and there are no race conditions. The only exception is in the simulation where a second thread reads the keyboard commands.

#### Node operations

- **Neighbour**: each neighbour is alive if its last valid state is less than 4s old. With one state per second, the node tolerates 3 lost packets before declaring it dead. A dead neighbour is removed from the table together with its statistics, so it no longer contributes to either the gradient or the learning.
- **Sensor reading**: a reading older than 5s is not used.
- **Consensus alert**: it's the only FSM of the node, with two states (ALERT_OFF and ALERT_ON) inside RoundTask, because it's the only decision that depends on what happened before. Gradient and escape route are outputs computed at every round from the current values. The alert turns on only if the local anomaly exceeds 0.7 and at least one neighbour exceeds it too. It turns off only when the anomaly drops below 0.4 and no neighbour agrees any more. Between 0.4 and 0.7 the state stays as it was. This prevents a faulty sensor from raising the alarm.

#### Algorithms

- **Gradient**: A node in anomaly has dist = 0. The others take the minimum dist among the alive neighbours and add 1, saving the chosen neighbour in via. The node discards the offers that go through itself (via == NODE_ID, split horizon) to prevent two neighbouring nodes from increasing each other's distance forever.
- **Escape route**: escape_to is the alive neighbour with the highest known dist, but only if it is farther from the hazard than this node. A neighbour at 99 is never chosen.

#### Protocol

Each node sends a JSON state per second, in broadcast on UDP port 5005. In the simulation each node receives in unicast on `127.0.0.1` at port 5200 + id.

| Field | Meaning |
| --- | --- |
| id | Identifier of the node |
| boot | Random token per boot, two nodes with the same id and different tokens are reported |
| anomaly | Local anomaly, from 0 to 1 |
| dist, via | Distance from the hazard and the neighbour it comes from |
| alert | Consensus alert |
| escape_to | Neighbour to escape towards, or null |
| ts | Time of sending |
| mu, sigma, n | Statistics of the model, in one state every 15s |

I chose UDP broadcast and not MQTT because MQTT requires a broker. The broker would be a central node, which is not suitable for a distributed network.

### model.py

Written by Chuqi Jiang, kept for the demonstration. node.py uses three functions: `anomaly_score(values)`, `get_params()` and `merge_params(others)`.

The node learns its own normal temperature, with incremental mean and variance, and computes two scores between 0 and 1:

- *level*: how far the reading deviates from the mean (in standard deviation) with a minimum deviation of 0.5 °C
- *rate*: how much the temperature rose in the last 10s

The anomaly is the maximum of the two. The model only learns from readings with a score below 0.4, so it does not mistake the hazard for the new normal, and it does not judge the level before 20 readings.

**Distributed learning**: the nodes do not exchange readings but only mu, sigma and n. Every 15s a node merges the statistics of the alive neighbours with its own, with mean and variance weighted by n, with n capped at 300 so that the model keeps adapting.

### sim.py

Without hardware the system is tested with sim.py, which starts three node.py in a line, in unicast on `127.0.0.1`, and simulates the anomaly in place of the sensor. It sends the nodes commands as if from the keyboard and reads their status lines to verify the checks of each scenario.

```
python aggregate/sim.py --scenario scenarioName
```

| Scenario | What it verifies |
| --- | --- |
| nominal | No anomaly, all nodes at dist = 99, no alert |
| alert | A single node in anomaly, the gradient updates, but the alert stays off because a node on its own is not enough |
| consensus | Two neighbouring nodes in anomaly, the alert triggers, then turns off when they cool down |
| failure | The node in the middle dies, on the other side the distance goes back to 99 within the timeout |
| rejoin | The node comes back and the gradient rebuilds itself |
| coldstart | All nodes start together with the hazard already present |

After each step the script prints the state of the nodes and the result of the checks (OK or FAIL). A node can also be started by hand, using one terminal for each. Example with two neighbouring nodes:

```
MODE=unicast NODE_ID=1 NEIGHBORS=2 python aggregate/node.py
MODE=unicast NODE_ID=2 NEIGHBORS=1 python aggregate/node.py
```

On Windows:
```
$env:MODE="unicast"; $env:NODE_ID="1"; $env:NEIGHBORS="2"; python aggregate/node.py
$env:MODE="unicast"; $env:NODE_ID="2"; $env:NEIGHBORS="1"; python aggregate/node.py
```

In the terminal of the node `a` turns the anomaly on or off, a number between 0 and 1 sets it and `q` closes the node.

## 3. Circuit

The modules are connected to each other through the Qwiic (I2C) connector of the board, and the LED and the matrix are built into the UNO Q.

![Circuit](circuit.png)

### Connection table

| Component | Connection |
| :--- | :--- |
| Modulino Thermo | Qwiic connector (I2C, 3.3 V) |
| Power supply | USB-C 5 V, from a power bank |