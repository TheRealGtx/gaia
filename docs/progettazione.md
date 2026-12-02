### Embedded Systems and IoT - ISI LT - a.y. 2025/2026

AGGIUGNERE SEZIONE SU COME RUNNARE, BREVE INTRO SU ARDUINO UNO Q, FUNZIONAMENTO DEI VARI FILE PYTHON (SE NON CÈ GIÀ), RICONTROLLARE TUTTO, TESTARE CODICE

## Gaia: rete di nodi per il rilevamento di anomalie termiche

Ogni nodo è un Arduino UNO Q con un sensore di temperatura. I nodi parlano solo con i vicini, senza server. Ognuno calcola quanto è lontano dal pericolo usando il gradiente, fa partire un'allerta solo se un vicino è d'accordo e mostra sulla matrice LED da che parte allontanarsi.

Lo UNO Q ha due processori, e il progetto è diviso di conseguenza:

- **MCU**: sensore, LED e matrice, architettura a task e FSM sincrone
- **MPU**: rete, modello di anomalia e calcolo distribuito, in Python

I due lati parlano tramite il Bridge di Arduino, che permette al lato Linux di chiamare funzioni dello sketch:

![schema di funzionamento](Gaia_structure.png)

---

## 1. MCU

### Soluzione proposta

Ho progettato lo sketch con un'architettura a task e FSM sincrone. Una classe astratta Task con init(period) e tick(), e uno Scheduler che a ogni periodo chiama i task il cui periodo è scaduto. I task comunicano solo attraverso uno stato condiviso (SystemState). Il lato Linux scrive in questo stato tramite le callback del Bridge, che sono la parte a eventi del sistema (vedi Bridge).

![FSM](gaia_FSM.png)

Le FSM Sense e Supervisor producono delle variabili condivise che altre FSM leggono:
- Sense produce temp, hum e valid, letti da Supervisor e dal Bridge
- Il Bridge produce net (dist, dir e alert) e lastContact, letti da Supervisor, Matrix e Led
- Supervisor produce mode, letto da Matrix e Led

Contact corrisponde a `now - lastContact < 5 s`.

Dettaglio per ogni FSM:

- **Sense**: legge temperatura e umidità dal Modulino Thermo (HS3003 tramite I2C) e produce temp, hum e valid. Una lettura non è valida (!ok) se il sensore non risponde o se il valore non è finito o è fuori dal range del sensore (da -40 a 125 °C). In SN0 ogni lettura valida aggiorna i valori e azzera il contatore errors, una lettura non valida lo incrementa. Alla terza lettura non valida di fila il task entra in SN1, che indica il sensore guasto, e mette valid = false. Una lettura valida lo riporta in SN0. Il periodo è 500 ms perché la MPU chiede la lettura una volta al secondo, quindi campionare a metà di quel periodo garantisce che il valore restituito sia vecchio di al massimo 500 ms.

- **Supervisor**: decide se il nodo lavora in rete o da solo, e produce la variabile mode. Parte in SV0 (mode = FAILSAFE_QUIET) e finché la MPU non comunica l'MCU non sa nulla della rete. Ogni chiamata show_state() aggiorna lastContact. Se il contatto è recente il task passa in SV1 (mode = NETWORK) e il nodo mostra lo stato calcolato dalla rete. Se non arriva nessun contatto per 5 s torna in SV0. In SV0 Supervisor dà l'allerta da solo: entra in SV2 (mode = FAILSAFE_ALARM) sopra i 45 °C ed esce sotto i 40 °C. Questo avviene solo quando la MPU è bloccata o ancora in avvio. In SV2 una lettura non valida non spegne l'allarme così il nodo resta in allarme in caso di guasto. Se in SV2 ritorna il contatto con la MPU si ritorna in SV1. Il periodo è 500 ms così il timeout di 5 s viene rilevato quando sono passati tra i 5 e i 5.5s.

- **Matrix**: disegna la matrice LED 8×13 della scheda e legge mode e net. In MX0 il nodo non è in rete e la matrice mostra una "X". In MX2 lampeggia tutta la matrice. In MX1 il nodo è in rete e matrix.drawNet(net, tick) disegna una figura che dipende dai valori di net (se alert = true allora dist = 0):

  | Condizione | Figura disegnata |
  | --- | --- |
  | dir = 0 e dist > 0 | Due punti al centro (nessun pericolo) |
  | dir ≠ 0 e dist > 0 | Frecce che scorrono verso la direzione di fuga |
  | dir ≠ 0 e dist = 0 | Frecce che scorrono e bordo che lampeggia (il pericolo è sul nodo) |
  | dir = 0 e dist = 0 | Lampeggia tutta la matrice (il pericolo è sul nodo e non ci sono vicini sicuri) |

    Il contatore tick fa avanzare l'animazione. Il periodo è 150 ms, le frecce completano un ciclo in 6 tick (900 ms) e il bordo lampeggia ogni 2 tick (300 ms).

- **Led**: pilota i due LED RGB della scheda leggendo mode e net. In L0 il nodo non è in rete e i LED sono bianchi. In L2 è in allarme locale e il LED rosso cambia stato a ogni tick. In L1 il nodo è in rete e il colore varia in base al valore di net, nel seguente modo:

  | colore | Condizione |
  | --- | --- |
  | Rosso | dist = 0 o alert (questo nodo è il pericolo) |
  | Ambra | dist = 1 (1 salto dal pericolo) |
  | Verde | dist tra 2 e 98 (pericolo lontano) |
  | Blu | dist = 99 (nessun pericolo noto) |

    Il periodo è 250 ms per avere un lampeggio a 2 Hz (250ms × 2 = 0.5s). led.set() scrive sui pin solo quando il colore cambia.

- **Scheduler**: esegue i task con un timer. Il periodo base è 50 ms, ovvero l'MCD dei periodi (500, 500, 150, 250).

### Bridge

La MPU (lato Linux) chiama tre funzioni dello sketch. Sono callback che arrivano in modo asincrono rispetto allo scheduler, quindi sono progettate secondo il modello a eventi. Non toccano mai il bus I2C né la matrice, leggono o scrivono solo SystemState e terminano in tempo limitato.

| Funzione | Cosa fa |
| --- | --- |
| float read_temp() | Restituisce l'ultima temperatura letta da Sense, oppure NaN se valid = false |
| float read_hum() | Come sopra per l'umidità |
| show_state(dist, dir, alert) | Salva lo stato calcolato dalla rete e aggiorna lastContact |

### Stato condiviso e gestione race condition

```cpp
struct NetState {           // scritto da show_state()
    int  dist;              // 0 = pericolo qui, tra 1 e 98 = salti, 99 = nessun pericolo noto
    int  dir;               // -1 sinistra, 0 nessuna, +1 destra
    bool alert;             // allerta
};

struct SystemState {
    float temp, hum;
    bool valid;
    unsigned long lastContact;
    NetState net;
    Mode mode;              // Supervisor: NETWORK, FAILSAFE_QUIET, FAILSAFE_ALARM
};
```

dist, dir e alert vanno letti insieme. La callback scrive tutta NetState dentro una sezione critica breve. Matrix, Led e Supervisor copiano NetState e lastContact all'inizio del loro
tick() (anche loro in sezione critica) e poi lavorano sulla copia.

## 2. Circuito

I moduli si collegano tra di loro con il connettore Qwiic (I2C) della scheda e il led e la matrice sono integrati nell'UNO Q.

![Circuito](circuit.png)

### Tabella dei collegamenti

| Componente | Collegamento |
| :--- | :--- |
| Modulino Thermo | Connettore Qwiic (I2C, 3.3 V) |
| Alimentazione | USB-C 5 V, da un power bank |

---

## 3. Sottosistema distribuito (Python, lato Linux)

### Architettura

Sul lato Linux di ogni scheda girano due processi, avviati come servizi systemd all'accensione e riavviati se terminano:

- **main.py**: l'app Arduino, l'unico processo che usa il Bridge.
- **node.py**: il nodo distribuito. È lo stesso programma su ogni scheda, cambia solo NODE_ID (l'identificativo del nodo) e la lista dei vicini (NEIGHBORS).

Sono due processi separati perché App Lab esegue l'app Arduino in un container Docker e da lì un broadcast UDP non raggiunge il Wi-Fi. Comunicano su `127.0.0.1`, porta UDP 5006, con uno scambio domanda/risposta una volta al secondo.

![Comunicazione tra nodi](Gaia_communication.png)

main.py ha un solo compito periodico (1s): legge il sensore dall'MCU e se la lettura è valida la manda a node.py. Dalla risposta ricava la direzione di fuga dir e la passa allo sketch con show_state. Le schede sono in fila con gli id crescenti da sinistra a destra, quindi fuggire verso un id più alto significa andare a destra.
- Se escape_to è un vicino la freccia punta verso di lui
- Se non c'è un vicino più sicuro, punta lontano da via (il vicino da cui arriva il pericolo)

Se node.py non risponde, main.py non chiama show_state, dopo 5 s il Supervisor nell'MCU passa da solo in modalità di sicurezza.

### Task di node.py

node.py usa la stessa architettura dello sketch: una classe Task con un periodo e tick(), e uno Scheduler cooperativo con periodo base 500ms, l'MCD dei periodi (500, 1000, 15000). Tra un tick e l'altro lo Scheduler attende sui due socket (select) e, appena arriva un messaggio, chiama il suo gestore: è la parte a eventi, come le callback del Bridge sull'MCU.

| Task | Periodo | Cosa fa |
| --- | --- | --- |
| RoundTask | 500ms | Calcola l'anomalia dall'ultima lettura, poi un round del calcolo distribuito: gradiente, FSM dell'allerta e via di fuga |
| ParamTask | 15s | Fonde le statistiche dei vicini vivi nel modello locale |
| StateTask | 1s | Invia lo stato ai vicini (uno ogni 15 porta anche mu, sigma e n) e stampa la riga di log |

| Evento | Gestore | Cosa fa |
| --- | --- | --- |
| Stato di un vicino (UDP 5005) | on_neighbour_message() | Lo valida e aggiorna la tabella dei vicini |
| Lettura da main.py (UDP 5006) | on_sensor_request() | Salva la lettura e risponde subito con lo stato del nodo |

Motivazione dei periodi:
- Stato ogni secondo: lo stato di un incendio non cambia in meno di un secondo e un messaggio al secondo per nodo è un costo di rete trascurabile.
- RoundTask a 500ms: metà del periodo dello stato, quindi lo stato del nodo riflette l'ultimo messaggio ricevuto con al massimo mezzo secondo di ritardo.
- Parametri ogni 15s: le statistiche di un ambiente cambiano lentamente. Mandarle in uno stato su 15 invece che in tutti riduce di 15 volte il costo dell'apprendimento.
- La risposta a main.py è un evento e non un task: main.py aspetta la risposta al massimo 0.5s, quindi rispondere al tick successivo arriverebbe tardi.
- Nello stesso tick i task girano in ordine RoundTask, ParamTask, StateTask, così lo stato inviato contiene il round appena calcolato e le statistiche appena fuse.

Concorrenza: task e gestori girano tutti nello stesso thread, quindi lo stato del nodo non ha bisogno di lock e non ci sono race condition. L'unica eccezione è la simulazione: un secondo thread legge i comandi da tastiera (su Windows select funziona solo sui socket) e scrive un solo valore, l'anomalia simulata, con un'assegnazione che in Python è atomica. Ogni gestore cattura le proprie eccezioni: un pacchetto malformato non ferma lo Scheduler.

### Operazioni del nodo

- **Vicino**: ogni vicino è vivo se il suo ultimo stato valido ha meno di 4s. Con uno stato al secondo, il nodo tollera 3 pacchetti persi prima di dichiararlo morto. Un vicino morto viene tolto dalla tabella insieme alle sue statistiche, quindi non contribuisce più né al gradiente né all'apprendimento.
- **Lettura del sensore**: una lettura più vecchia di 5s non si usa. Se main.py si blocca il nodo non deve continuare a valutare una temperatura vecchia.
- **Ruolo nel gradiente**: è ricalcolato a ogni round dai valori correnti. Le uscite sono dist e via, ovvero il vicino da cui arriva la distanza.
- **Allerta di consenso**: è l'unica FSM del nodo, con due stati (ALERT_OFF e ALERT_ON) dentro RoundTask, perché è l'unica decisione che dipende da cosa è successo prima. Gradiente e via di fuga invece sono uscite ricalcolate a ogni round dai valori correnti. L'allerta si accende solo se l'anomalia locale supera 0.7 e almeno un vicino la supera. Si spegne solo quando l'anomalia scende sotto 0.4 e nessun vicino è più d'accordo. Tra 0.4 e 0.7 lo stato resta quello che era. Serve per evitare che un solo sensore guasto possa dare l'allarme.

### Algoritmi usati

- **Gradiente**: Un nodo in anomalia ha dist = 0. Gli altri prendono la dist minima tra i vicini vivi e aggiungono 1, salvando in via il vicino scelto. Il nodo scarta le offerte che passano da lui stesso (via == NODE_ID, split horizon) per evitare che due nodi vicini continuino ad aumentarsi la distanza all'infinito. 
- **Via di fuga**: escape_to è il vicino vivo con la dist nota più alta, ma solo se è più lontano dal pericolo di questo nodo. Un vicino a 99 non viene mai scelto.
- **Modello di anomalia**: (`sensing_ml/model.py`, non scritto da me ma lasciato per la dimostrazione). Il nodo impara la propria temperatura normale, con media e varianza incrementali, e calcola due punteggi compresi tra 0 e 1:
  - *livello*: quanto la lettura si scosta dalla media, in deviazioni standard, con una deviazione minima di 0.5 °C contro il rumore del sensore
  - *velocità*: di quanto la temperatura è salita negli ultimi 10s.

  L'anomalia è il massimo dei due. Il modello impara solo da letture con punteggio sotto 0.4, così non scambia il pericolo per la nuova normalità, e non giudica il livello prima di 20 letture.
- **Apprendimento federato**: I nodi non si scambiano letture ma solo mu, sigma e n. Ogni 15s un nodo fonde le statistiche dei vicini vivi con le proprie, con media e varianza pesate per n, con n limitato a 300 perché il modello continui ad adattarsi.

### Protocollo

Ogni nodo invia uno stato JSON al secondo, in broadcast sulla porta UDP 5005. Nella simulazione ogni nodo riceve invece in unicast su `127.0.0.1` alla porta 5200 + id.

| Campo | Significato |
| --- | --- |
| id | Identificativo del nodo |
| boot | Token casuale per avvio: due nodi con lo stesso id e token diversi vengono segnalati |
| anomaly | Anomalia locale, da 0 a 1 |
| dist, via | Distanza dal pericolo e vicino da cui arriva |
| alert | Allerta di consenso |
| escape_to | Vicino verso cui fuggire, o null |
| ts | Istante di invio |
| mu, sigma, n | Statistiche del modello, in uno stato ogni 15s |

Ogni pacchetto ricevuto viene validato:
- id intero non negativo
- dist intero tra 0 e 99
- anomaly numero finito tra 0 e 1
- via ed escape_to interi o null

Ho scelto UDP broadcast e non MQTT perché MQTT richiede un broker. Il broker sarebbe un nodo centrale che non è adatto a una rete distribuita.

### Guasti

Possono avvenire diversi tipi di guasti, qui riassunti:

| Guasto | Cosa succede |
| --- | --- |
| Un nodo si spegne | Dopo 4s i vicini lo considerano morto. Chi riceveva la distanza solo da lui passa a 99 entro il timeout |
| Il nodo torna | Al primo stato valido i vicini lo riaccettano e il gradiente si ricostruisce da solo |
| node.py o tutta la MPU si blocca | L'MCU non riceve show_state per 5s ed entra in modalità di sicurezza, con un allarme locale |
| main.py si blocca | node.py smette di ricevere letture, dopo 5s la lettura è scaduta e il nodo non la usa più |
| Il sensore si guasta | Sense entra in SN1 e il Bridge restituisce NaN, quindi main.py non invia nulla a node.py |
| Pacchetti malformati | Validati e scartati, il nodo continua a funzionare |
| Due schede con lo stesso NODE_ID | Il token boot diverso lo rivela e il nodo lo segnala |

### Simulazione

Senza hardware su cui testarlo, il sottosistema distribuito si prova con `aggregate/sim.py`. Lo script avvia N veri processi node.py sullo stesso portatile, in unicast su `127.0.0.1`, e simula l'anomalia al posto del sensore.

| Scenario | Cosa verifica |
| --- | --- |
| nominal | Nessuna anomalia, tutti i nodi a dist = 99, nessuna allerta |
| alert | Un solo nodo in anomalia, il gradiente si aggiorna, ma l'allerta resta spenta perché un nodo da solo non basta |
| consensus | Due nodi vicini in anomalia, scatta l'allerta, poi si spegne quando si raffreddano |
| failure | Muore il nodo in mezzo, dall'altra parte la distanza torna a 99 entro il timeout |
| rejoin | Il nodo torna e il gradiente si ricostruisce da solo |
| coldstart | Tutti i nodi partono insieme con il pericolo già presente |