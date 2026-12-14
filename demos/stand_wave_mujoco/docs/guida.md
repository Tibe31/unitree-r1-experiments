# Guida del progetto stand_wave_mujoco (2026-12-04)

Etichette: **[misurato]** = osservato in queste prove; **[inferenza]** = deduzione non verificata.

## 1. La domanda e come è nata
Dopo il progetto «saluta la persona» (robot sospeso, saluto in anello aperto) l'utente ha chiesto se ha senso far salutare il robot **con i piedi a terra, in equilibrio**, e se serve un training. Prima di addestrare abbiamo misurato se la policy esistente `lungo1` regge.

## 2. Cosa controlla la policy [letto dai metadati ONNX e dalla configurazione del task]
- 24 giunti: 12 gambe, 2 vita (roll, yaw), 10 braccia. Ingresso 83 valori: velocità angolare, gravità proiettata, comando (3), fase (2), posizione (24), velocità (24), ultima azione (24). Uscita 24 azioni. **Nessun ingresso «dove voglio il braccio».**
- Nel training il premio `pose` tiene le braccia vicino alla posa di default (tolleranza 0,05 rad da fermo, 0,1 rad su spalle/gomiti/polsi): la policy non ha mai visto un braccio alzato. Il training include spinte casuali (`push_robot`).

## 3. Come si combinano policy e saluto
Ogni 20 ms il controllore calcola `target_q = default + azione × scala` per tutti i 24 giunti. `WaveController.PolicyStep` **sostituisce solo i 5 valori del braccio destro** con quelli di `arm_wave.wave_pose(...)`; il PD a 200 Hz porta i motori ai bersagli. Le 5 azioni della policy sul braccio vengono scartate. Il `PolicyController` di base non è copiato: è importato e specializzato.
Un solo processo scrive su `rt/lowcmd` (il bridge calcola la coppia dall'ultimo messaggio): per questo policy e saluto stanno nello stesso controllore.

## 4. Risultati [misurato, simulazione]
Vedi la tabella del README. Punti chiave:
- **A (riferimento):** fermo, 0,9° di inclinazione, spostamento 1 mm.
- **B, C:** con osservazioni vere cade in tutte le 10 prove, 1,3–1,4 s dopo l'inizio del saluto (mentre il braccio sale: 0,8 s di alzata), con inclinazione finale ~105°.
- **D, E:** nascondendo alla policy posizione e velocità dei 5 giunti del braccio destro (valori come a riposo) non cade mai; il braccio segue il saluto (spalla a −2,18 rad contro un bersaglio di −2,2) e il robot cammina alla velocità richiesta in E.
- **Lettura [inferenza]:** il problema non era la meccanica (il braccio da solo non basta a far cadere il robot) ma gli **ingressi mai visti**: la rete reagiva a un braccio «fuori posa» come a uno squilibrio. È l'esito atteso quando si cambia la distribuzione degli ingressi rispetto al training.

## 5. Limiti [da non dimenticare]
1. **Simulazione deterministica:** le 5 ripetizioni sono quasi identiche (differenze di millesimi). Non misurano la variabilità: sono una conferma, non una statistica. Non conosciamo il **margine** di stabilità.
2. **Un solo saluto, un solo robot ideale:** nessuna spinta, nessuna variazione di massa, attrito o ritardo, nessun rumore sui sensori. Il training originale ne aveva alcune: andrebbero provate.
3. **Nascondere le osservazioni è un trucco, non una soluzione robusta:** la policy non sa dove sia il braccio e non lo compensa. Funziona perché il braccio è leggero rispetto al corpo [inferenza]. Con un oggetto in mano o saluti più energici potrebbe non bastare.
4. **Robot reale:** nessuna prova. Il gioco fra simulazione e robot (ritardi, attuatori, attrito) può cambiare tutto; l'equilibrio su gambe vere è molto più rischioso del robot sospeso.
5. Il saluto è applicato a 50 Hz (ogni passo della policy) e non a 200 Hz: per un'oscillazione di 1,5 Hz basta, non verificato per movimenti più rapidi.

## 6. Cose imparate lungo la strada
- **Il robot non sta in piedi «da solo» con il solo PD sulla posa di default:** avviando il robot con i giunti a zero e la rampa di 3 s (pensata per quando c'è la band elastica) cade a 1,1–1,2 s, prima che la policy parta. Soluzione: partire già nella posa di default e far girare la policy subito (`--stand-time 0`).
- Con il simulatore **fermo finché non arriva il primo `LowCmd`** il robot non crolla in attesa del controllore.
- Il campo `reserve[0]` di `LowCmd` (libero) è usato come marcatore «saluto in corso» fra controllore e simulatore: serve solo al test, non va usato sul robot reale.

- **Contatti dei piedi (2026-12-09):** il simulatore registra, per ogni campione, i contatti piede-pavimento (conteggio e forza normale per piede) e quelli di altre parti del corpo. Controllo [misurato]: forza normale totale sui piedi 283,7 N contro peso 283,8 N (massa sotto il bacino × 9,81), 4 punti di contatto per piede, 0 altrove. Con `--viewer`: nella finestra di MuJoCo, tasto `C` (punti di contatto) e `F` (forze) [conoscenza generale di MuJoCo, usati ma non verificati uno per uno].
- Con la finestra aperta il processo andava in *segmentation fault* alla chiusura (il thread della finestra la usava ancora): si risolve facendo terminare il thread e chiamando `viewer.close()` prima di uscire.

## 6c. Prove di spinta (2026-12-10) [misurato, simulazione]
Metodo: a un istante scelto si **somma una velocità al bacino** (stesso meccanismo dell'evento `push_robot` del training, `push_by_setting_velocity` di mjlab: ogni 5-6 s, x e y fino a ±0,5 m/s, z ±0,4, rotazioni fino a ±0,52 rad/s, yaw ±0,78). Direzioni: avanti (x+), indietro (x-), sinistra (y+), destra (y-). Istanti: 5,4 s (braccio in salita) e 7,0 s (braccio alzato che saluta; il saluto va da ~4,9 s a ~9,5 s). Una prova per cella (la simulazione è deterministica). `./run_push.sh "A D"`, tabella con `summarize_push.py`.
Scenari: **A** = fermo senza saluto (riferimento); **D** = fermo con saluto e osservazioni del braccio azzerate.
Esito (numero = inclinazione massima dopo la spinta; CADE = caduto):

| Intensità (m/s) | 0,5 (training) | 0,8 | 1,1 | 1,6 | 2,2 |
|---|---|---|---|---|---|
| A, 8 combinazioni direzione×istante | tutte in piedi (3–7°) | tutte in piedi | tutte in piedi (5–9°) | cade 1/8 (x+ a 7,0 s) | cade 6/8 (non provato dove era già caduto) |
| D, 8 combinazioni | tutte in piedi (2–6°) | tutte in piedi | tutte in piedi (3–11°) | cade 3/8 (x+ a 5,4 e 7,0 s; y- a 5,4 s) | cade 3/8; 2 non provati perché già caduti a 1,6 |

Letture:
- **Fino a 1,1 m/s (più del doppio del massimo del training) nessuna caduta, né in A né in D.** [misurato]
- **Il margine di D è un po' più basso di quello di A:** D cade già a 1,6 m/s in x+ e in y- (a 5,4 s), A solo in x+ a 7,0 s; a 2,2 m/s la maggioranza cade in entrambi. Ordine di grandezza: circa un gradino della griglia in meno. [misurato, griglia grossolana]
- Le spinte laterali verso sinistra (y+) sono le meglio sopportate in entrambi gli scenari (nessuna caduta a 2,2 m/s). [misurato]
- **Limiti:** griglia grossolana (0,5 / 0,8 / 1,1 / 1,6 / 2,2), una prova per cella, solo due istanti, solo impulsi di velocità sul bacino in 4 direzioni; nessuna variazione di massa, attrito, ritardo o rumore; nessuna prova sul robot reale. Non è provata la camminata (E) né il saluto con policy non modificata (B, che cade comunque).
- **Conseguenza per il piano:** il trucco di azzerare le osservazioni del braccio non indebolisce molto la robustezza alle spinte nel caso ideale; un nuovo training con braccia casuali resta la soluzione pulita (non dipende dal trucco), ma non è urgente per questo motivo. Più rilevanti per il robot reale: ritardo delle azioni, massa e rigidezza dei motori.

## 6d. Robustezza a ritardo, massa e motori (2026-12-11) [misurato, simulazione]
**Perché.** Finora il robot era ideale: comandi istantanei, masse esatte, motori come nel training (il training non randomizza massa, guadagni PD né ritardi: guida principale, sezione 27). Un robot vero non è così. Il test non dice com'è il robot vero (non lo conosciamo): dice **quanto margine ha la policy** prima di cadere.
**Le imperfezioni provate (una alla volta, poi insieme):**
- **Ritardo del comando** (`--cmd-delay-ms`): ogni messaggio ai motori parte con N ms di ritardo. Vale per TUTTO il comando, saluto compreso (il vecchio `--action-delay` del controllore di base ritardava solo le azioni della policy, a passi di 20 ms, e non il saluto). Si misura con l'orologio (`time.monotonic`), non contando i cicli. Ritardo realmente ottenuto [misurato]: voluto 20/40/60/80 → medio 22–23 / 43 / 63 / 83 ms, massimo 26 / 46 / 66 / 85 ms (i cicli sono da 5 ms).
- **Ritardo dello stato** (`--state-delay-ms`): implementato, **non ancora provato**.
- **Massa:** `--payload KG` aggiunge massa al polso destro (oggetto in mano; il centro di massa resta quello del polso e l'inerzia scala in proporzione: approssimazione, un oggetto vero sta più lontano); `--mass-scale S` scala massa e inerzia di tutto il robot. Il peso nel modello passa da 283,8 N a 288,7 / 293,6 / 303,4 N (+0,5/1/2 kg) e a 255,4 / 312,2 / 340,6 N (×0,9/1,1/1,2) [misurato, conferma che la modifica ha effetto].
- **Motori più morbidi o rigidi** (`--kp-scale`, `--kd-scale`): il controllore invia guadagni kp e kd moltiplicati (×0,7/0,85/1,15). È un modo di simulare un motore la cui rigidezza reale non coincide con quella del training; non tocca i 5 giunti extra tenuti fermi né lo smorzamento di emergenza.

**Risultati a una imperfezione per volta** (esito; numero = inclinazione massima del bacino dopo il primo secondo; 14 s simulati, saluto da 5 a 9,6 s):

| Imperfezione | A (fermo, nessun saluto) | D (saluto, osservazioni del braccio azzerate) |
|---|---|---|
| nessuna | in piedi, 1,0° | in piedi, 2,0° |
| ritardo comando 20 ms | in piedi, 1,0° | in piedi, 2,2° |
| 40 ms | in piedi, 2,5° | in piedi, 3,3° |
| **60 ms** | **CADE a 2,1 s** | **CADE a 2,1 s** |
| 80 ms | CADE a 2,4 s | CADE a 2,2 s |
| +0,5 / +1 / +2 kg al polso | in piedi, 1,1 / 1,2 / 1,3° | in piedi, 3,6 / 5,6 / 6,3° |
| massa totale ×0,9 / ×1,1 / ×1,2 | in piedi, 0,8 / 1,2 / 1,4° | in piedi, 1,8 / 2,3 / 2,6° |
| guadagni ×0,7 / ×0,85 / ×1,15 | in piedi, 2,0 / 1,4 / 0,8° | in piedi, 3,8 / 2,6 / 1,8° |

Letture:
- **Il ritardo è il punto debole:** la soglia sta fra 40 e 60 ms, con e senza saluto. Coerente con la prova sul cammino (guida principale 31: cade già con 40 ms aggiunti all'azione). Massa e guadagni, nei valori provati, non fanno cadere. [misurato; una prova per cella]
- **Il margine sulle caviglie si consuma:** con 2 kg al polso o guadagni ×0,7 (scenario D) la policy chiede alle caviglie bersagli **oltre il fine corsa** (fino a 0,72 rad oltre; la caviglia ha −0,87…0,58 rad). Il robot resta in piedi, ma è lì che il margine finisce. Il livello di sicurezza taglia questi bersagli ai limiti del modello; nel caso base non taglia mai nulla. [misurato] (Rilanciando senza livello di sicurezza gli esiti non cambiano: vedi sotto.)
- **Coppia dei motori:** il modello HA un limite di coppia per giunto (60 N·m anche/ginocchia/vita/spalle pitch e roll, 50 caviglie, 33 spalla yaw/gomito/polso; letti da `actuatorfrcrange` nell'XML). **Correzione:** nel riepilogo di piano avevo scritto che il simulatore non limita la coppia: era sbagliato, avevo letto il campo `forcerange` dell'attuatore, che non è quello usato. Nei casi che reggono nessun giunto sta mai al limite (0% del tempo); nei casi che cadono, al massimo il 3–7% del tempo (ginocchio, anca): il limite non è la causa della caduta. I limiti del robot vero non sono noti: da chiedere a Unitree.

**Imperfezioni insieme** (scenario D salvo dove indicato; spinta di 1,1 m/s in avanti a 5,4 s, la direzione peggiore; senza ritardo questa spinta è sopportata):

| Prova | A | D |
|---|---|---|
| spinta, nessuna imperfezione | in piedi (8°) | in piedi (8,5°) |
| spinta + ritardo 40 ms | **cade** a 6,2 s | **cade** a 8,7 s (ripetuta: 6,3 s; senza livello di sicurezza: 6,8 s) |
| spinta + 2 kg al polso | in piedi (9°) | in piedi (10°) |
| spinta + guadagni ×0,7 | **cade** a 6,0 s | **cade** a 6,2 s |
| ritardo 40 ms + 1 kg + guadagni ×0,85, senza spinta | in piedi (11,6°) | **cade**: a 10,2 s; ripetuta a 7,2 e 7,5 s; senza livello di sicurezza a 9,8 s |
| stessa combinazione + spinta | in piedi (22°) | **cade** a 6,0 s |

Letture:
- **I margini non si sommano ma si mangiano a vicenda:** ognuna delle tre imperfezioni da sola (40 ms, 1 kg, ×0,85) è sopportata anche da D, ma insieme D cade, mentre A (senza saluto) resta in piedi, anche se con 11,6° di inclinazione. Il saluto toglie margine. [misurato: 4 cadute su 4 per la combinazione in D]
- **Già un ritardo di 40 ms o guadagni ×0,7 bastano a far cadere con una spinta che senza difetti è sopportata** (1,1 m/s, più del doppio del training). [misurato]
- Il livello di sicurezza non è la causa delle cadute (rilanciate senza: cadono lo stesso).

**Limiti [da non dimenticare]:**
1. Simulazione sola. Il ritardo di tempo simulato non coincide esattamente con quello nominale: il ritardo è in millisecondi di orologio reale e il simulatore gira a circa 0,83–0,92 volte il tempo reale (rapporto sottostimato: il tempo misurato include l'attesa iniziale). I valori in tempo simulato sono quindi al più ~10–15% più piccoli di quelli indicati.
2. Una prova per cella (due o tre per le combinazioni): con il ritardo basato sull'orologio non c'è determinismo perfetto, ma le ripetute hanno dato lo stesso esito.
3. La massa del polso è un'approssimazione; guadagni e massa sono scalati in blocco, non per giunto; manca l'attrito, il rumore dei sensori, il ritardo dello stato, i limiti di coppia del robot vero (ignoti).
4. Il vero ritardo del robot R1 non è noto: va misurato sul robot (vedi `README.md`, lista per il robot reale).

## 6e. Struttura del codice pensata per il robot reale
- `safety.py` (solo numpy, nessun MuJoCo né DDS): `TargetGuard` taglia ogni bersaglio nei limiti del giunto ed eventualmente ne limita la velocità (`--max-target-speed`, spento di default); `Watchdog` smorza i motori se lo stato non arriva da più di `--stale-ms` (200 ms; nelle prove l'età massima dello stato è stata ~17 ms: nessun intervento falso). I limiti sono letti da `data/joint_limits.json`, generato dal modello con `export_joint_limits.py`: sono i limiti del **modello**, non verificati sul robot vero.
- `perturb.py` (solo libreria standard): `DelayLine`/`DelayedPublisher` (ritardi di prova). Fuori dal percorso normale: con ritardo 0 non vengono nemmeno usati.
- `wave_controller.py`: opzioni divise in tre gruppi: rete (`--domain`, `--iface`; erano scritti nel codice come `1` e `lo`), sicurezza (`--no-safety`, `--max-target-speed`, `--stale-ms`), **solo test**, spente di default (`--cmd-delay-ms`, `--state-delay-ms`, `--kp-scale`, `--kd-scale`, `--mask-arm-obs`, `--test-marker`). Il marcatore del saluto in `reserve[0]` ora richiede `--test-marker`: sul robot vero non va mai usato.
- A fine prova il controllore salva `controller_cfg.json` (tutte le opzioni) e `controller_stats.json` (tagli di sicurezza per giunto, ritardo ottenuto, età massima dello stato).
- **Il ciclo del controllore resta nello stesso processo Python a 200 Hz**: sul robot vero non è detto che regga (la latenza di Python e di DDS va misurata); è un'incognita, non una garanzia.

## 6b. Possibili passi successivi
1. Provare la robustezza: ~~spinte~~ (fatte, 6c), ~~massa e guadagni~~, ~~ritardo del comando~~ (fatti, 6d); restano il **ritardo dello stato** (`--state-delay-ms`, implementato), l'attrito, il rumore sui sensori.
2. Se non regge: training con braccio destro a movimento casuale e premio `pose` allentato su quei giunti (circa 2 ore sulla GPU di questa macchina, [stima dalla guida principale]).
3. Solo dopo: ragionare sul robot reale.
