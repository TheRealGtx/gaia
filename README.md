# Gaia

Rete di schede Arduino UNO Q che rilevano un'anomalia di temperatura e si coordinano senza server: ogni scheda calcola da sola quanto è lontana dal pericolo (gradiente), alza un'allerta solo se un vicino è d'accordo (consenso con isteresi) e indica sulla matrice LED da che parte scappare.

Nato a Junction Finland 2026 (14–15 novembre 2026), team di tre: Giuliano, Chuqi, Pietro. Questo branch (`esame`) tiene solo il codice per l'esame di Embedded Systems and IoT; il progetto completo è nel branch `main`.

## Cosa c'è

| File | Dove gira | Cosa fa |
| --- | --- | --- |
| `app_lab/echofield_node/sketch/sketch.ino` | MCU della scheda (STM32) | Legge il sensore, pilota LED e matrice |
| `app_lab/echofield_node/python/main.py` | Linux della scheda | Ponte tra lo sketch (Bridge) e il nodo (UDP 5006) |
| `aggregate/node.py` | Linux della scheda | Il nodo: gradiente, consenso, via di fuga, heartbeat UDP coi vicini |
| `sensing_ml/model.py` | Linux della scheda, dentro `node.py` | Modello di anomalia e statistiche federate (`mu`, `sigma`, `n`) |
| `aggregate/sim.py` | Portatile | Simula un campo di nodi veri, senza hardware |

L'inventario completo, con chi ha scritto cosa e cosa è stato tolto, è in [`docs/esame/inventario.md`](docs/esame/inventario.md).

## Simulazione

Serve solo Python 3. Ogni nodo è un vero `node.py` in un processo separato, in unicast su `127.0.0.1`:

```bash
python aggregate/sim.py --list                   # gli scenari
python aggregate/sim.py --scenario consensus     # due nodi caldi: scatta l'allerta
python aggregate/sim.py --scenario failure       # muore il nodo in mezzo
python aggregate/sim.py --scenario reroute --topology ring --nodes 4
```
