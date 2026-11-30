# Inventario del codice

Branch `esame`: resta solo quello che serve alla simulazione (`aggregate/sim.py`) e il codice della scheda Arduino. Tutto il resto è stato eliminato qui ed è ancora intatto nel branch `main` e nel tag `junction-2026`.

**Chi l'ha scritto** viene da `git blame`: percentuale delle righe per autore, cioè chi le ha toccate per ultimo (non sempre chi le ha scritte per primo). TheRealGtx e Giuliano Manzi contano come Giuliano; pietombic, pietombi e Pietro come Pietro.

## Cosa resta

|File|Cosa fa|Chi l'ha scritto|Perché resta|
|---|---|---|---|
|`aggregate/node.py`|Il nodo distribuito, uguale su ogni scheda. Thread per heartbeat (1 s), sensore, ricezione, scambio parametri (15 s); calcola il gradiente `dist`, l'allerta di consenso con isteresi, `escape_to`; valida i pacchetti; lock sullo stato condiviso|Giuliano 96%, Chuqi 3% (777 righe)|Il cuore: lo esegue la simulazione e gira sulle schede|
|`aggregate/sim.py`|Un campo intero sul portatile: ogni nodo è un vero `node.py` in un processo; scenari (`nominal`, `alert`, `consensus`, `failure`, `rejoin`, `coldstart`, `reroute`) con verdetto|Giuliano 100% (339)|È la simulazione|
|`sensing_ml/model.py`|Modello di anomalia: media e deviazione standard incrementali (Welford), punteggio 0..1; condivide solo `mu`, `sigma`, `n` (statistiche federate)|Chuqi 100% (115)|Lo importa `node.py` per lo scambio dei parametri|
|`app_lab/echofield_node/sketch/sketch.ino`|Lato MCU (STM32). Espone via Bridge `read_temp`, `read_hum`, `set_pixels`, `show_state`; il `loop()` ridisegna la matrice LED ogni 150 ms|Chuqi 100% (153)|Codice Arduino, base della riprogettazione embedded|
|`app_lab/echofield_node/python/main.py`|Lato Linux della app Arduino: ogni secondo legge il sensore via Bridge, scambia lettura e stato con `node.py` su UDP 5006, colora i LED|Chuqi 77%, Giuliano 22% (261)|Codice Arduino: chiama le funzioni dello sketch|
|`README.md`|Cosa c'è nel branch e come lanciare la simulazione|Giuliano|Punto d'ingresso|
|`docs/esame/`|Documenti per l'esame|Giuliano|Progettazione|
|`LICENSE`, `.gitignore`, `.gitattributes`|Licenza MIT e configurazione git|Giuliano|Servono al repository|

## Cosa è stato eliminato

|Cartella / file|Cosa faceva|Chi l'ha scritto|
|---|---|---|
|`START.md`, `HANDOFF-linux.md`, `Plan.md`|Checklist di avvio, passaggio a GaiaMesh, programma dell'hackathon|Giuliano|
|`aggregate/` (`README.md`, `test_robustness.py`, `check_dashboard.py`, `netcheck.py`, `listen.py`)|Documentazione del nodo, test su pacchetti malformati, verifica del contratto col gateway, diagnostica di rete|Giuliano|
|`app_lab/echofield_node/` (`README.md`, `app.yaml`, `install_service.sh`, `setup_bridge.sh`, `run_board.sh`)|Servizi systemd, librerie del Bridge, avvio manuale, manifest App Lab|Giuliano (`app.yaml` Chuqi)|
|`sensing_ml/` (`README.md`, `calibrate.py`, `test_model.py`, `normal.csv`, `hazard.csv`)|Calibrazione e test del modello, registrazioni vere|Chuqi|
|`gemma/`|Report di situazione scritto da Gemma 3 1B|Chuqi (`report.py`), Giuliano (README)|
|`network/`|GaiaMesh: rete ad-hoc senza access point|Giuliano|
|`dashboard/`|Interfaccia Next.js, scene 3D, gateway FastAPI, simulazione grafica|Pietro 94–100%|
|`docs/` (`ARCHITECTURE.md`, `IMPLEMENTATION_GAP_ANALYSIS.md`, `HACKATHON_PRESENTATION.md`)|Documentazione tecnica, lacune, pitch|Pietro|

## Da ripulire nel refactoring

I file rimasti parlano ancora di cose eliminate. Il codice funziona lo stesso (la simulazione passa), ma il prof li leggerà:

- `aggregate/node.py`: docstring e commenti su dashboard, gateway, Gemma, `netcheck.py` (riga 565); i campi dell'heartbeat che servivano solo alla dashboard (`temperature`, `humidity`, `bytes_sent`, `bytes_if_raw_data`).
- `aggregate/sim.py`: `--broadcast` "per una dashboard" e `listen.py` (righe 11, 33, 322).
- `sensing_ml/model.py`: rimando a `calibrate.py` (riga 17).
- `app_lab/echofield_node/python/main.py`: rimandi a `run_board.sh`, `setup_bridge.sh`, `calibrate.py`, alla dashboard; la registrazione su CSV (`RECORD`) serviva solo alla calibrazione.
