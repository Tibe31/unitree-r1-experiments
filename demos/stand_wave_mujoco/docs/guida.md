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

## 7. Una policy sola o più? Tre architetture e perché scelgo la terza (2026-12-16) [ragionamento e progetto: nulla di quanto segue è ancora stato implementato né misurato, salvo dove indicato]

### 7.1 La domanda
Se addestriamo una policy più robusta (equilibrio stabile) e vogliamo che il robot sappia anche salutare, dove mettiamo il saluto?
(a) in una policy separata, «chiamata» al momento giusto durante l'inferenza; (b) nello stesso training che insegna a camminare; (c) fuori dalla rete.
Termini: **inferenza** = il robot esegue la rete già addestrata (a 50 Hz, ogni 20 ms), senza imparare più nulla. **Policy** = la rete: osservazioni in ingresso, azioni (bersagli dei giunti) in uscita. **Training** = la fase, lunga, in cui la rete impara in simulazione per tentativi (PPO).

### 7.2 Da cosa parto: i fatti misurati che vincolano la scelta
Prima di confrontare le soluzioni elenco cosa sappiamo già, perché è questo che esclude o favorisce le opzioni.
1. **Il training di `lungo1` non ha mai visto un braccio in movimento.** La ricompensa `pose` tiene le braccia vicine alla posa di default (guida principale, sezione 21), quindi le osservazioni di posizione e velocità del braccio, in training, stavano sempre in un intervallo stretto. [letto dal codice]
2. **Con la policy non modificata il saluto fa cadere il robot 10 volte su 10**, circa 1,4 s dopo l'inizio (prove B e C, sezione 4). [misurato]
3. **Il problema non è la meccanica del braccio, sono gli ingressi mai visti:** azzerando le osservazioni del braccio destro (prove D ed E) il robot non cade più, perché il braccio è leggero (3,4 kg su 28,9 kg). [misurato; la lettura «ingressi mai visti» è un'inferenza, ma la prova con le osservazioni azzerate la sostiene]
4. **Il trucco regge in condizioni ideali, ma poco margine:** combinando ritardo 40 ms + 1 kg al polso + guadagni ×0,85, D cade 4/4 mentre senza saluto resta in piedi (sezione 6d). Il saluto «mangia» margine. [misurato]
5. **Il saluto che abbiamo è scritto a mano** (`arm_wave.py`): una traiettoria che si può cambiare in qualsiasi momento senza toccare la rete.
6. **La policy ha 24 uscite: 12 gambe + 2 vita + 10 braccia (5 per lato).** Se le braccia vengono comandate da fuori, la rete ne ha 14.

### 7.3 Approccio 1 — Policy separate e un «selettore» che le chiama
Come funziona: una rete A per camminare e stare in piedi, una rete B per il saluto (oppure, per B, una traiettoria scritta a mano). Un livello superiore (codice, o un'altra rete) decide quale usare in ogni istante.
- **Pro:** ogni pezzo è semplice e si riaddestra da solo; se cambia il saluto, cambia solo B.
- **Contro, il principale:** **il passaggio da una all'altra.** Quando B parte, lo stato del robot (posa, velocità, peso che si sposta) è quello lasciato da A, e B è stata addestrata a partire da *altri* stati. È lo stesso errore visto nelle prove B e C: una rete che riceve ingressi mai visti. Vale anche al ritorno, da B ad A. Si può attenuare (movimenti lenti, fermarsi prima di salutare, interpolare), ma resta un punto fragile.
- **Dove ha senso:** saluto a robot fermo, con transizioni lente e controllate. Per il nostro caso («salutare mentre sta in piedi, forse camminando») è quasi quello che già abbiamo, e si è visto che A da sola non basta se il braccio si muove mentre A è attiva.
- **Nota:** il nostro attuale `wave_controller.py` è già una versione di questo approccio, col braccio al posto di B: la policy A governa tutto, poi il saluto sostituisce 5 bersagli.

### 7.4 Approccio 2 — Una policy sola che impara camminare e salutare insieme
Come funziona: un unico training. Il saluto diventa un **comando in più** accanto a `vx`, `vy`, `wz` (per esempio «saluta sì/no»), e una ricompensa premia il movimento del braccio quando il comando è acceso. La rete produce tutte le 24 uscite.
- **Pro:** equilibrio e braccio sono appresi *insieme*; la rete sa che il braccio sposta il peso e lo compensa; il gesto può dipendere dal resto (più ampio se sta fermo, più contenuto se cammina).
- **Contro:** (1) il saluto sta *dentro* la rete: cambiare gesto o aggiungerne uno nuovo (applauso, indicare qualcosa) significa riaddestrare; (2) servono ricompense per il saluto, delicate da bilanciare (rischio: la rete impara a salutare male pur di non cadere, o a camminare peggio); (3) più difficile capire cosa è andato storto quando qualcosa non va.
- **Dove ha senso:** quando il gesto deve **dipendere dall'equilibrio** in modo stretto, o è uno solo e non cambierà.

### 7.5 Approccio 3 — Gambe e vita apprese; braccia pilotate da fuori (il compromesso)
Come funziona: la policy controlla **solo gambe e vita (14 uscite)**. Le **braccia (10 giunti) sono un ingresso**, non un'uscita:
- **In training**, un **generatore di movimenti casuali** muove entrambe le braccia (traiettorie dolci, con ampiezze e velocità varie, entro i limiti dei giunti; in alcuni episodi ferme, in altri in moto). La policy impara a restare in equilibrio **qualunque cosa facciano le braccia**.
- **A runtime**, al posto del generatore c'è ciò che vuoi: il saluto scritto a mano, un gesto registrato, un altro movimento.
- Nelle osservazioni la rete continua a **vedere** posizione e velocità delle braccia (è l'informazione che le serve per compensare). Cambia solo che quelle osservazioni in training coprono ora tutto l'intervallo reale, non più un intervallo stretto.
- **Pro:** (1) risolve il problema vero (fatto 3 della sezione 7.2: ingressi mai visti) invece di aggirarlo con il trucco delle osservazioni azzerate; (2) **il gesto resta libero**: nuovo saluto, applauso, qualsiasi traiettoria, senza riaddestrare, per un cliente che vorrà gesti diversi è il vantaggio concreto; (3) il cambiamento rispetto al task attuale è contenuto: meno uscite, un generatore, una ricompensa `pose` da togliere per le braccia; (4) la rete non deve sapere *cosa* sia un saluto, solo restare stabile.
- **Contro:** (1) la rete non decide le braccia, quindi non può «usarle» per bilanciarsi (per esempio sbracciarsi per recuperare equilibrio dopo una spinta): su questo l'approccio 2 è più potente; (2) la stabilità dipende da quanto il generatore copre i gesti futuri: un movimento molto diverso da quelli casuali del training può ancora fare male; (3) in training bisogna far muovere le braccia con lo stesso PD usato a runtime (come, nel codice di mjlab, è un dettaglio da verificare: non l'ho ancora letto).
- **Nota di letteratura [conoscenza generale, non riletta per questa guida, da verificare]:** la separazione «gambe e vita apprese / braccia comandate da un altro modulo» è una scelta comune nei lavori recenti sugli umanoidi.

### 7.6 Confronto
| Criterio | 1. Policy separate + selettore | 2. Una policy sola | 3. Gambe apprese, braccia da fuori |
|---|---|---|---|
| Risolve «ingressi mai visti» | **No** (si sposta il problema alla transizione) | Sì | Sì |
| Cambiare gesto senza riaddestrare | Sì | **No** | **Sì** |
| Costo del training | Basso per pezzo | Alto (più ricompense da bilanciare) | Medio (task simile all'attuale + generatore) |
| Rischio di peggiorare la camminata | Basso | **Medio-alto** | Basso |
| La rete può usare le braccia per l'equilibrio | No | **Sì** | No |
| Facile capire cosa non va | Sì | No | Sì |
| Vicino a ciò che abbiamo già | Molto (è il nostro stato attuale) | Poco | Medio |

### 7.7 Cosa preferisco e come ci sono arrivato
Ho scelto l'approccio **3**. Il ragionamento, passo per passo, così lo si può ripetere o contestare:
1. **Qual è il problema reale?** Non la meccanica del braccio: la rete riceve ingressi mai visti (fatti 2-3). Una soluzione che non tocca questo punto lo sposta, non lo risolve.
2. **L'approccio 1 lo risolve?** No: la rete A resta addestrata con braccia ferme e, appena B muove il braccio mentre A è attiva, si ritorna al caso B/C già misurato. Si può far fermare il robot prima di salutare (e allora regge, come in A), ma è esattamente il caso che già sappiamo gestire, non un progresso. Lo scarto.
3. **Restano 2 e 3. Cosa distingue davvero?** Una sola domanda: *la rete deve decidere le braccia?* Se no, non c'è motivo di farle imparare un gesto: ogni gesto in più diventa un training in più. Per il nostro scopo (saluto, e probabilmente altri gesti scelti dal cliente) le braccia **non** servono per bilanciarsi: servono per gesti. Quindi 3.
4. **Il costo della scelta.** Rinuncio alla capacità, che avrebbe solo l'approccio 2, di usare le braccia per recuperare l'equilibrio. È un prezzo vero, ma nessuna prova l'ha mostrato come necessario: nelle prove di spinta (6c) il robot regge 1,1 m/s a braccia ferme o con saluto.
5. **Verifica di fattibilità sul codice esistente.** Il passaggio da 24 a 14 uscite è semplice dal lato dell'inferenza (il controllore già sostituisce 5 bersagli del braccio con quelli del saluto; si tratterebbe di sostituirne 10). Dal lato del training è la parte da verificare (vedi 7.9).
6. **Cosa mi farebbe cambiare idea:** (a) se le prove mostrassero che serve usare le braccia per tenere l'equilibrio, passerei al 2 (o a un ibrido: approccio 3 per le gambe + una piccola correzione delle braccia appresa); (b) se il cliente volesse **un solo** gesto, fisso, e legato al movimento, il 2 diventa competitivo; (c) se la lettura del codice di mjlab rendesse il 3 molto più costoso del previsto.

### 7.8 Correzioni a quanto detto in chat il 2026-12-14
- Avevo scritto che con l'approccio 3 la rete passerebbe «da 24 a 10 uscite»: **sbagliato**. Sono **14** (12 gambe + 2 vita); i 10 giunti delle braccia sono quelli che escono dalla rete. In un altro punto avevo parlato di «14 giunti pilotati»: anche quello era invertito (i pilotati da fuori sono 10).
- Il passaggio sulla letteratura è conoscenza generale e **non l'ho riletta**: va trattato come non verificato.
- La stima dei tempi di training (7.9) è un ordine di grandezza, non una misura.

### 7.9 Scelte ancora aperte e cose da verificare prima di implementare
Decisioni (da prendere insieme):
1. **Generatore delle braccia:** movimenti casuali generati (consigliato: copre più gesti, nessun dato da raccogliere) o gesti registrati (più realistici ma pochi)?
2. **Randomizzare nello stesso training anche ritardo, massa e guadagni** dei motori (sezione 6d: sono i punti deboli misurati)? Suggerito sì: ritardo 0-60 ms, massa extra al polso 0-2 kg, guadagni ×0,7-×1,3. I valori sono un punto di partenza dai nostri test, non una scelta verificata.
3. **Attrito e rumore dei sensori:** il training originale ne ha già (attrito 0,3-1,6; rumore sulle osservazioni): da provare anche in simulazione di test, finora non l'abbiamo fatto.

Da verificare nel codice di mjlab (non letto):
- Come far muovere i 10 giunti delle braccia con un generatore e il **loro PD** quando non sono nell'azione della rete (un termine di comando o evento?).
- Se mjlab supporta ritardo del comando e randomizzazione di massa/guadagni PD, o se vanno aggiunti.
- Il nuovo numero di osservazioni: l'attuale 83 diventerebbe **73** se si toglie `last_action` delle braccia (10 valori); da confermare quando si scrive il task.
- Quali termini di ricompensa toccano le braccia (`pose`, penalità sui giunti) e come adattarli.

Ordine di grandezza del training [stima, non misurata]: il training originale (3000 iterazioni, 2048 ambienti) è durato 1 h 52 min sulla GPU di questa macchina; con generatore e randomizzazione conviene prevedere più ore (e più iterazioni), da misurare con una corsa breve.
Prima di un training lungo, una corsa breve per controllare che il robot non peggiori rispetto a `lungo1` su camminata e spinte (confronto con 6c e 6d come riferimento).
