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

## 8. Piano del training robusto «Unitree-R1-Flat-Robust» (2026-12-17) [piano; le verifiche sul codice sono letture, nulla è stato eseguito]

### 8.1 Obiettivo e criteri di successo
Una nuova policy che (1) cammina e sta in piedi come `lungo1`, (2) resta in equilibrio mentre le braccia si muovono, **con le osservazioni vere** (senza il trucco `--mask-arm-obs`), (3) tollera ritardo, massa e guadagni diversi dal training. Si misura con gli stessi test già fatti, così il confronto è diretto:

| Test (già disponibile) | `lungo1` oggi | Criterio per la nuova policy |
|---|---|---|
| B: saluto con osservazioni vere (sezione 4) | cade 10/10 | **0 cadute** |
| Spinta 1,1 m/s durante il saluto (6c) | regge solo con il trucco | regge **con osservazioni vere** |
| Ritardo del comando (6d) | regge ≤ 40 ms, cade a 60 | regge **≥ 60 ms** (obiettivo) |
| 40 ms + 1 kg + guadagni ×0,85 con saluto (6d) | cade 4/4 | **regge** |
| Camminata 0,3 m/s (E) | cammina | non peggiore di `lungo1` |

I numeri-soglia sono miei obiettivi, non risultati.

### 8.2 Cosa ho verificato leggendo mjlab (1.2.0) e il task attuale [lettura del codice]
1. **Le azioni si possono dividere in termini.** `ActionManager` smista il vettore d'azione tra i termini in base a `action_dim` di ciascuno. Un termine con `action_dim = 0` è quindi possibile: non consuma uscite della rete e, a ogni passo di fisica, può impostare i bersagli dei giunti. È così che i 10 giunti delle braccia possono essere pilotati da un generatore. [dedotto dal codice, non provato]
2. **Il termine attuale** (`JointPositionActionCfg`, `actuator_names=(".*",)`) controlla tutti i 24 giunti; si può restringere ai 14 di gambe e vita. `scale` accetta un dizionario per giunto.
3. **Ritardo:** esiste `DelayedActuatorCfg` (avvolge un attuatore, ritarda posizione/velocità/coppia di `delay_min_lag…delay_max_lag` passi di **fisica**: con passo di 5 ms, 12 passi = 60 ms) e l'evento `dr.sync_actuator_delays` che campiona un ritardo per ambiente. La nostra prova in sim2sim ritarda tutto il messaggio ai motori: è equivalente nelle intenzioni, ma non è identico (non verificato).
4. **Guadagni:** `dr.pd_gains` (`kp_range`, `kd_range`, operazione `scale`). **Massa:** `dr.pseudo_inertia` scala massa e inerzia insieme; `dr.body_mass` cambia solo la massa (avvisa di non usarla per cambi di densità). **Attrito, centro di massa, bias dei sensori, spinte:** già nel task attuale.
5. **Limiti di coppia in training:** gli attuatori di R1 hanno `effort_limit` 60/50/33 N·m, gli stessi del modello di `unitree_mujoco` (letti dall'XML nella sezione 6d): coerenti.
6. **Ricompense che toccano le braccia** (da correggere, altrimenti penalizzano il movimento che noi imponiamo): `pose` (`variable_posture`, tutti i giunti), `stand_still` (tutti i giunti), `joint_acc_l2`, `joint_pos_limits`. Un caso a parte: `angular_momentum` penalizza il momento angolare di tutto il corpo e un braccio che oscilla lo aumenta; la rete non può evitarlo.
7. **`self_collisions`** è già una penalità: braccia casuali non devono andare a toccare il corpo.
8. **Osservazioni:** la rete passa da 83 a **73** ingressi se si toglie `last_action` delle braccia (10 valori: 83 − 10); `joint_pos` e `joint_vel` restano a 24 giunti (la rete *vede* le braccia).

### 8.3 Cosa cambia rispetto a `Unitree-R1-Flat`
1. **Azioni:** `JointPositionActionCfg` solo su anche, ginocchia, caviglie e vita (14, con le stesse scale di prima); nuovo termine `arm_trajectory` a 0 uscite che imposta i 10 bersagli delle braccia.
2. **Generatore delle braccia** (per ambiente, ricampionato a ogni episodio e a tratti): modalità *ferme* (circa il 30% del tempo: i casi già visti), *traiettorie casuali dolci* (punti d'arrivo casuali in una scatola per giunto, interpolazione `smoothstep`, durate 0,5–2 s, velocità limitata), *saluto* (includendo la nostra posa alzata: spalla pitch −2,2, roll −1,2, gomito 0,9 con oscillazione a 1,5 Hz), sia braccio destro sia sinistro. Gli intervalli devono stare nei limiti dei giunti e **fuori dalle zone di autocollisione**: si calibrano con una scansione preliminare sul modello (fase 0).
3. **Ricompense:** `pose`, `stand_still`, `joint_acc_l2`, `joint_pos_limits` ristrette ai 14 giunti di gambe e vita; `angular_momentum`: da valutare se ridurre il peso o lasciarlo (decisione dopo una corsa breve).
4. **Randomizzazione di dominio (valori di partenza, derivati dai nostri test, non verificati come ottimi):**
   - ritardo del comando: **0–50 ms** (0–10 passi di fisica), un valore per ambiente a ogni reset;
   - guadagni `kp` e `kd`: **×0,7–×1,3**;
   - massa totale: **×0,85–×1,25** (con `pseudo_inertia`), più un carico **0–2 kg** su ciascun polso (oggetto in mano; stessa approssimazione di prima: centro di massa invariato);
   - invariati: attrito (0,3–1,6), bias dei sensori, centro di massa del busto, spinte (fino a 0,5 m/s), rumore sulle osservazioni.
5. **Dimensioni:** 14 uscite, 73 ingressi. Il controllore del sim2sim (`PolicyController` asserisce 83 ingressi) va generalizzato (le braccia vengono dal saluto o dalla posa di default, non dalla rete).

### 8.4 Fasi
| Fase | Cosa | Tempo [stima, non misurato] |
|---|---|---|
| 0 | Senza training: (a) scansione delle pose delle braccia senza autocollisione sul modello MuJoCo; (b) lettura dello script di esportazione ONNX (deve produrre metadati per 14 giunti: `joint_names`, `action_scale`, guadagni); (c) lettura del supporto al ritardo delle osservazioni (esiste `delay` in `observation_manager`) | 1 sessione |
| 1 | Scrivere task, generatore, eventi; registrarlo; prova di fumo di 3 iterazioni (si controlla: il termine a 0 uscite funziona, ingressi 73, nessun errore) | 1 sessione |
| 2 | Corsa breve (~300 iterazioni): le braccia si muovono davvero, il robot non crolla subito, il peso di `angular_momentum` ha senso | circa 15 min di training |
| 3 | Training lungo: 2048 ambienti, ordine di **5000–6000 iterazioni** (il precedente: 3000 in 1 h 52) | **circa 4–6 h**, ipotesi |
| 4 | Esportazione ONNX e batteria di test del §8.1 con gli script esistenti (`run_test.sh`, `run_push.sh`, `run_robust.sh`), **senza** `--mask-arm-obs` | 1 sessione |

Vincoli già noti: RAM di WSL 7,6 GB (non aprire `play.py` durante il training), GPU RTX 5060 da 8 GB.

### 8.5 Rischi
1. **Randomizzazione troppo forte:** la rete diventa prudente e non cammina bene. Mitigazione: valori di partenza moderati, confronto con `lungo1` in camminata; eventuale curriculum (allargare i range nel tempo).
2. **Generatore poco realistico:** gesti troppo diversi da quelli veri (autocollisioni, velocità eccessive) o troppo facili (la rete non impara a compensare). Mitigazione: scansione della fase 0, mix di modalità, test finale proprio col nostro saluto.
3. **Ritardo in training ≠ ritardo in sim2sim:** il primo ritarda i bersagli di posizione dentro la simulazione, il secondo l'intero messaggio. Mitigazione: valutazione finale con i test 6d (non si assume l'equivalenza).
4. **Il ritardo reale del robot non è noto:** il training copre 0–50 ms, ma il valore vero va misurato sul robot.
5. **Il training lungo può non migliorare:** una prima corsa breve non garantisce nulla sul risultato finale; un solo seed non misura la variabilità.

### 8.6 Scelte aperte (proposta in grassetto)
1. Generatore delle braccia: **casuale con modalità «saluto» incluse** / gesti registrati.
2. Randomizzare ritardo, massa e guadagni nello stesso training: **sì, con i valori di §8.3** / no, prima solo le braccia.
3. Attrito e rumore dei sensori: **già nel training; aggiungerli alle prove sim2sim dopo il training** / provarli prima.
4. Ritardo delle osservazioni (stato letto in ritardo): **rimandare** (implementato nei test, `--state-delay-ms`, non ancora provato) / includerlo ora.
5. Dove vive il codice: **nuovo progetto isolato `training/r1_robust/` nel repo, con README, AGENTS e guida propri, e i file del task copiati nel clone `unitree_rl_mjlab` per lanciare il training** / dentro `unitree_rl_mjlab/` del repo. (Il clone `unitree_rl_mjlab` oggi non è modificato: aggiungere file lì lo rende «sporco».)

### 8.7 Dove si interviene: mappa dei file e flusso dei dati (2026-12-17) [letto dal codice; il codice nuovo non esiste ancora]
**Due mondi collegati da un solo file (`policy.onnx`).** Mondo 1 = training (clone `~/workspace/unitree_rl_mjlab`, mjlab con fisica MuJoCo-Warp su GPU, 2048 robot in un solo processo). Mondo 2 = prova/uso (simulatore `unitree_mujoco` con fisica MuJoCo su CPU + controllore Python, due processi che parlano solo via DDS: il nostro `stand_wave_mujoco`). Il robot reale sostituirebbe il simulatore nel mondo 2.
**Osservazioni e azioni sono implementate due volte** e devono coincidere: nel mondo 1 dai manager di mjlab, nel mondo 2 da `PolicyController.BuildObs/PolicyStep`. Un errore di allineamento è la causa tipica dei fallimenti sim2sim.

**Fatti verificati leggendo il codice:**
- Il numero di uscite della rete **non è scritto da nessuna parte**: `mjlab/rl/vecenv_wrapper.py:21` lo legge da `action_manager.total_action_dim`, cioè la somma delle dimensioni dei termini d'azione definiti in `velocity_env_cfg.py` (blocco `actions`, righe ~152-158: un solo termine `joint_pos`, `actuator_names=(".*",)` = tutti i 24 giunti). Per avere 14 uscite si restringe quel termine.
- L'osservazione `actions` usa `mdp.last_action` = `env.action_manager.action` (`mjlab/envs/mdp/observations.py:80`): con 14 uscite diventa da sola di 14 valori e gli ingressi passano da 83 a 73. `joint_pos` e `joint_vel` restano a 24 (usano tutti i giunti).
- Le ricompense sono nel dizionario `rewards` di `velocity_env_cfg.py` (righe ~258-358), con i valori specifici di R1 in `config/r1/env_cfgs.py`; le funzioni sono in `mjlab/tasks/velocity/mdp/rewards.py` (es. `variable_posture`, riga 303: sceglie i giunti con `asset_cfg.joint_names`, che è una regex).
- `ActionManager.process_action` smista il vettore d'azione tra i termini in base a `action_dim`; il passo di fisica chiama `apply_action` di ogni termine a ogni sottopasso (`manager_based_rl_env.py` ~riga 372). Un termine con `action_dim = 0` è quindi possibile.
- Task scoperti automaticamente: `src/tasks/__init__.py` chiama `import_packages(__name__, ["utils", ".mdp"])`. Una **cartella nuova** sotto `src/tasks/` con il proprio `__init__.py` che registra il task viene scoperta senza modificare file esistenti (attenzione: una cartella chiamata `mdp` è esclusa dall'import automatico).
- **Problema trovato nell'esportazione ONNX (controllo (b) della fase 0):** `VelocityOnPolicyRunner.save` (`src/tasks/velocity/rl/runner.py`) esporta l'ONNX e poi scrive i metadati con `get_base_metadata` (`mjlab/rl/exporter_utils.py`). Quella funzione (1) **richiede che esista un termine d'azione chiamato `joint_pos`** di tipo `JointPositionAction`; (2) scrive `joint_names`, `joint_stiffness`, `joint_damping`, `default_joint_pos` per **tutti i 24 giunti**; (3) scrive `action_scale` con i valori **del solo termine `joint_pos`** (14 con il nuovo design). Risultato: lunghezze diverse e nessuna indicazione di *quali* 14 giunti siano le uscite. Rimedio: una sottoclasse del runner (nella cartella nuova) che aggiunge ai metadati una chiave `action_joint_names` (i nomi dei 14 giunti, in ordine); il termine delle gambe deve restare chiamato `joint_pos`.
- Il clone `unitree_rl_mjlab` è oggi **pulito** (solo `__pycache__`): aggiungere una cartella nuova non modifica nessun file tracciato.

**Mappa (chi tocca cosa):** nessuna modifica a mjlab (libreria), `velocity_env_cfg.py`, `env_cfgs.py`, `r1_constants.py`, `rl_cfg.py`, `scripts/train.py`, né al simulatore `sim_ground.py`. Cartella nuova nel clone (sorgente di verità nel repo, `training/r1_robust/`): `__init__.py` (registrazione), `robust_env_cfg.py` (la ricetta), `arm_trajectory.py` (generatore), `runner.py` (metadati). Nel mondo 2: `wave_controller.py` (nuova classe a 14 uscite, opzione `--policy`) e le opzioni `--policy` negli script `run_*.sh`.

### 8.8 Struttura di ingressi e uscite della rete: vedere non è ordinare

Gli ingressi (cosa la rete vede) e le uscite (cosa la rete ordina) sono due cose indipendenti. Un giunto può essere visto senza essere comandato.

| Parte dell'ingresso | Prima (lungo1) | Ora (robusta) | Contiene le braccia? |
|---|---|---|---|
| velocità angolare del busto | 3 | 3 | no |
| gravità proiettata | 3 | 3 | no |
| comando (vx, vy, wz) | 3 | 3 | no |
| fase del passo (seno e coseno) | 2 | 2 | no |
| `joint_pos` (posizione meno default) | 24 | 24 | sì (10 valori) |
| `joint_vel` (velocità) | 24 | 24 | sì (10 valori) |
| `last_action` (ordini del passo prima) | 24 | 14 | no |
| **Totale ingressi** | **83** | **73** | |

- Gli ingressi scendono di 10 solo perché `last_action` perde le 10 voci delle braccia (24+24+14+3+3+3+2 = 73).
- Le uscite scendono da 24 a 14: la rete ordina solo gambe (12) e vita (2). Le braccia le muove il generatore (`arm_traj`).
- `last_action` non contiene più le braccia perché non sono ordini suoi. `joint_pos` e `joint_vel` le contengono ancora: la rete deve sapere dove sono e come si muovono, perché un braccio che si alza sposta il baricentro e spinge sul busto, e la compensazione la fanno le gambe.
- Motivo del fallimento di lungo1 con il saluto vero (10 cadute su 10): non aveva mai visto braccia in movimento in addestramento. Le vedeva, ma non sapeva cosa farne.
- Alternativa scartata: togliere le braccia anche da `joint_pos` e `joint_vel` (ingressi = 3+3+3+2+14+14+14 = 53). La rete sarebbe cieca sulle braccia e peggiore nel compensarle.

### 8.9 Cosa succede durante un training, in parole

Stato: descrizione concettuale. I punti marcati (non verificato) non sono stati letti nel codice.

**A. Preparazione (una volta sola, all'avvio)**

1. Si lancia `python scripts/train.py Unitree-R1-Flat-Robust ...`. `train.py` cerca il nome nel registro dei task. I task si registrano da soli quando i pacchetti di `src/tasks/` vengono importati.
2. Un task è un pacchetto di 4 oggetti: `env_cfg` (la ricetta del mondo), `play_env_cfg` (versione per guardare), `rl_cfg` (la ricetta dell'apprendimento), `runner_cls` (la classe che guida il training e salva i file).
3. Dalla ricetta del mondo mjlab costruisce l'ambiente: la scena (robot R1 dal file MJCF + terreno piano), copiata 2048 volte nella GPU, e i sei manager: commands, observations, actions, events, rewards, terminations.
4. Dalle dimensioni dell'ambiente si costruisce la rete: ingresso = somma delle dimensioni dei termini di osservazione (73), uscita = `total_action_dim` (14). L'actor è un MLP 512-256-128 con attivazione ELU, definito in `rl_cfg.py`. Accanto all'actor c'è un critic, una seconda rete che stima «quanto è buona una situazione» (non verificato in dettaglio: è la struttura standard di PPO con rsl-rl).
5. Il runner (`VelocityOnPolicyRunner`) crea l'algoritmo PPO e un buffer vuoto.

**B. Il ciclo, ripetuto a ogni iterazione (1 iterazione = 24 passi × 2048 robot)**

1. Reset: i robot che iniziano un episodio passano dagli eventi `reset`: posizione e giunti iniziali con un po' di rumore, attrito, bias encoder, centro di massa; nella versione nuova anche ritardo, guadagni e massa. Lo stato iniziale non lo «legge» uno script: sta nei tensori della fisica (GPU).
2. Il command manager sceglie un comando (vx, vy, wz) a caso per ogni robot (dettaglio di quando lo cambia: non verificato).
3. L'observation manager esegue una funzione per ogni termine (gyro, gravità, comando, fase, `joint_pos`, `joint_vel`, `last_action`), aggiunge il rumore (solo alla vista dell'actor), concatena nell'ordine fisso e normalizza. Risultato: 2048 vettori da 73.
4. La rete riceve i 73 numeri e produce 14 numeri. In training la policy è stocastica: la rete dà la media e poi si estrae un valore a caso intorno a essa (`init_std` 1.0 all'inizio): così prova azioni diverse.
5. L'action manager smista: i 14 numeri vanno al termine `joint_pos`, che calcola `bersaglio = default + azione × scala`. Il termine `arm_traj` (0 uscite) ignora la rete e calcola il bersaglio delle braccia dal generatore.
6. Quattro sottopassi di fisica da 5 ms. A ognuno: i bersagli arrivano agli attuatori, che calcolano la coppia (PD: `kp·(bersaglio−q) + kd·(0−dq)`, con ritardo e guadagni randomizzati, limitata dal massimo di coppia), poi MuJoCo-Warp avanza di 5 ms.
7. Il reward manager calcola il punteggio: somma pesata di tutti i termini di `rewards`. Il termination manager controlla se l'episodio è finito (caduto o tempo scaduto; condizione esatta di caduta non verificata).
8. Il passo (ingresso, azione, punteggio, finito sì/no) va nel buffer. Si ripete dal punto 3 per 24 passi: 24 × 2048 = 49152 esempi.
9. Aggiornamento PPO. Il critic dice «mi aspettavo X di punteggio futuro». Si confronta con il punteggio realmente ottenuto: la differenza è il «vantaggio». Le azioni con vantaggio positivo diventano più probabili, quelle con vantaggio negativo meno, con un limite (clip) per non cambiare la rete troppo in un colpo. Anche il critic si corregge.
10. Ogni 100 iterazioni: checkpoint `.pt` + export `policy.onnx` + metadati. I numeri vanno su TensorBoard.

**C. Cosa NON succede**: le uscite non si «confrontano» con un valore giusto. Non esiste una risposta corretta da imitare. La ricompensa è un punteggio che arriva dopo che l'azione ha avuto effetto, e PPO rende più probabili le azioni seguite da punteggi migliori del previsto.

**D. Fine**: l'ultimo `policy.onnx` è il ponte verso il Mondo 2.

### 8.10 Quadro generale: cosa serve per trainare una policy e chi fa cosa

Un training ha **quattro ingredienti**. Il task è solo uno dei quattro.

| Ingrediente | Cos'è | Dove sta | Lo scriviamo noi? |
|---|---|---|---|
| Lanciatore | il programma che parte | `scripts/train.py` | no, esiste |
| Task (la ricetta) | cosa vede il robot, cosa può fare, come viene premiato, come impara | `src/tasks/velocity/...` | sì, in una cartella nuova |
| Motore | la libreria che esegue la ricetta: manager, fisica, attuatori, randomizzazioni | `mjlab` (nel `.venv`) | no, esiste |
| Apprendista | l'algoritmo PPO che aggiorna la rete | `rsl-rl` (nel `.venv`) | no, esiste |
| (Il robot) | modello MJCF + attuatori (kp, kd, limiti di coppia) | `src/assets/robots/unitree_r1/` | no, esiste |

Flusso (una riga = un passaggio di informazioni):

```
python scripts/train.py Unitree-R1-Flat-Robust            [LANCIATORE]
   │ 1. cerca il nome nel registro (src/tasks/__init__.py importa tutto da solo)
   ▼
TASK  (config/r1_robust/__init__.py lo registra)           [RICETTA]
   ├─ env_cfg   = ricetta del mondo   (robust_env_cfg.py, parte da velocity_env_cfg.py)
   ├─ rl_cfg    = ricetta dell'apprendimento (rl_cfg.py: rete 512-256-128, PPO, lr...)
   └─ runner    = chi guida il training e salva i file  (runner.py)
   │ 2. env_cfg → MOTORE mjlab costruisce l'ambiente   [MOTORE]
   │      robot (r1_constants.py + MJCF) × 2048 copie su GPU
   │      + 6 manager: commands, observations, actions, events, rewards, terminations
   │ 3. rl_cfg → rsl-rl costruisce rete e PPO          [APPRENDISTA]
   ▼
CICLO (ripetuto migliaia di volte)
   stato fisico ─► observation manager ─► RETE (73→14) ─► action manager ─► attuatori PD
        ▲            (73 numeri)                           (smista 14 / 0)       │
        │                                                                        ▼
        └────────────────────── fisica 4×5 ms ◄───── coppie ───────────────  nuovo stato
                                      │
                                      ▼
                      reward manager (punteggio) + termination manager (finito?)
                                      │
                                      ▼
                         PPO aggiorna la rete (ogni 24 passi)
   │ ogni 100 iterazioni
   ▼
checkpoint .pt  +  policy.onnx (con metadati)  ────►  MONDO 2 (simulatore + controllore)
```

**Spiegarlo in 30 secondi:** «Il task è la ricetta: dice al motore come è fatto il mondo (cosa vede il robot, cosa può comandare, quanto viene premiato) e all'apprendista come deve imparare. `train.py` accende tutto. Il motore simula 2048 robot insieme. L'apprendista guarda i punteggi e ritocca la rete. Alla fine esce un file, `policy.onnx`, che è l'unica cosa che si porta fuori.»

### 8.11 Chiarimenti di vocabolario: policy, PPO, ricompense, «cosa vede» il robot

**Policy, PPO, critic**
- La **policy è la rete neurale** (nel training si chiama *actor*): una funzione che riceve i 73 numeri e restituisce i 14. È l'unica cosa che finisce nell'ONNX.
- **PPO non è una rete: è il metodo con cui si modificano i pesi della rete** (l'«allenatore»; la rete è il «cervello»). Il codice di PPO sta nella libreria `rsl-rl`, non lo scriviamo noi. Finito l'allenamento, PPO non serve più.
- Il **critic** è una seconda rete, usata solo in training per stimare quanto sia buona una situazione. Verificato nel codice: `critic_terms` = osservazioni dell'actor + altre (es. `base_lin_vel`, la velocità vera del busto, che il robot reale non misura bene). Non finisce nell'ONNX.

**Chi decide i voti**: lo decide il progettista, nel dizionario `rewards` del task. Ogni voce è `func` (la funzione che calcola il numero, in `rewards.py`) + `weight` (peso: positivo = premio, negativo = penalità) + `params`. Il punteggio di un passo è la somma dei termini pesati. PPO non decide cosa sia «bravo»: cerca solo di alzare il punteggio. Se si premia la cosa sbagliata, la rete impara la cosa sbagliata.

**Task, rl_cfg, apprendista**
- Task (`env_cfg`) = il **problema**: mondo, cosa vede la rete, cosa può comandare, come viene valutata, quali disturbi subisce. Lo scriviamo noi.
- `rl_cfg` = le **impostazioni** del metodo di studio (grandezza della rete, velocità di apprendimento...). Non è il codice di PPO.
- PPO (in `rsl-rl`) = il metodo di studio. Non si tocca.

**Cosa significa «cosa vede il robot»**
- Il robot non ha occhi. La rete è una funzione che riceve un elenco di numeri e ne restituisce un altro. **Se un'informazione non è in quell'elenco, per la rete non esiste.** Può solo dedurla da quello che ha.
- «Definire cosa vede» = scegliere le voci di `actor_terms` nel task. Il vettore d'ingresso è quelle voci messe in fila **nell'ordine dell'elenco**.
- Cosa riceve la rete oggi: velocità angolare del busto, gravità proiettata, comando, fase, posizione e velocità dei giunti, ultima azione. **Non** riceve: posizione assoluta nello spazio, velocità vera del busto, posizione dei piedi rispetto al suolo, massa trasportata, se la stanno spingendo.
- Esempi: togliere `joint_vel` rende la rete cieca sulla velocità dei giunti (cammina peggio). Aggiungere `base_lin_vel` la farebbe camminare meglio, ma sul robot vero non si misura bene, quindi non si potrebbe fornire.
- **Vincolo**: ciò che entra in `actor_terms` in training va fornito anche a runtime, nello stesso ordine (è il lavoro di `BuildObs` nel controllore). Per questo l'actor contiene solo grandezze misurabili sul robot (giroscopio, encoder); il critic, che esiste solo in training, può avere anche quelle non misurabili.
- Per le braccia: restano visibili (`joint_pos` e `joint_vel` a 24 giunti) perché la rete deve sapere dove sono per compensarle; sparisce solo la loro parte da `last_action`, perché gli ordini alle braccia non sono più suoi.

### 8.12 Come si assegnano i voti e cosa cambierebbe per un salto a piedi pari

**Come si «spiega» alla rete cosa è giusto**
- Non si spiega nulla: dopo ogni passo di 20 ms la rete riceve **un solo numero**, il punteggio.
- Il punteggio lo calcolano funzioni Python scritte da noi, a partire da grandezze fisiche che in simulazione conosciamo con precisione (velocità vera, altezza, forze di contatto). La rete non le vede: vede solo i suoi 73 ingressi.
- Esempio vero (`track_linear_velocity`, `rewards.py`): `exp(−errore²/std²)` con errore = (comando − velocità vera)² su x,y + (velocità z)². Con std = 0,5: errore 0 → 1,00; errore 0,25 m/s → 0,78; errore 1 m/s → 0,02. Peso +1,0 = premio.
- Penalità = voci con peso negativo (`body_orientation_l2` −1,0; `is_terminated` −200).
- La rete impara provando azioni, in parte a caso, e rendendo più probabili quelle seguite da somme di punteggio più alte. Non sa il perché: «camminare» non esiste come concetto, esiste solo «queste azioni fanno guadagnare punti».
- Rischio: scorciatoie (es. buttarsi in avanti e cadere se il guadagno immediato supera la penalità). Per questo ci sono tante voci: ognuna chiude una scorciatoia.

**Struttura del task (pseudocodice)**: mondo, comando, osservazioni, azioni, eventi, ricompense (nome → funzione + peso), terminazioni.

**Salto a piedi pari** (idea, non implementata, non verificata): cambia la ricetta, non PPO né il motore. Tradurre «saltare» in grandezze misurabili:
| Pezzo del salto | Misura | Tipo |
|---|---|---|
| i due piedi staccano insieme | forza di contatto di entrambi i piedi ~ 0 | premio |
| il busto sale | altezza del busto sopra quella da fermo | premio |
| piedi insieme | differenza di altezza tra i piedi | penalità |
| atterraggio morbido | `soft_landing` (esiste già) | penalità |
| non cade | `body_orientation_l2`, `is_terminated` | come prima |
- Si tolgono le ricompense che premiano l'alternanza (`foot_gait`, `feet_air_time`; funzione esatta non letta). Il comando cambia significato (es. altezza da raggiungere). La fase del passo andrebbe forse sostituita.
- Nuova ricompensa tipo `volo_a_piedi_pari`: forza di contatto per piede (come `soft_landing`), «a terra» se > soglia (da tarare), premio se nessun piede è a terra.
- **Difficoltà: l'esplorazione.** All'inizio la rete non salta mai, quindi non incassa mai il premio del volo e non ha motivo di provarci. Il camminare ha premi graduali, il salto è «tutto o niente». Rimedi usuali (conoscenza generale, non verificata su R1): premi graduali (alzare il busto → staccare un piede → entrambi), curriculum (stare in piedi → piegarsi → saltare), traiettoria di riferimento da imitare.
- Non so se un salto a piedi pari su R1 sia ottenibile con poche modifiche: sarebbe un lavoro per tentativi.

### 8.13 Chi legge la ricetta del task: i manager [letto dal codice di mjlab 1.2.0]

La ricetta (`env_cfg`) è solo un elenco di dati: non esegue nulla. La eseguono i **manager** di mjlab, creati dall'ambiente `ManagerBasedRlEnv` (`envs/manager_based_rl_env.py`, righe ~289-291, che passa a ciascuno la sua parte di ricetta).

| Voce della ricetta | Manager (file in `mjlab/managers/`) | Cosa fa |
|---|---|---|
| `observations` | `ObservationManager` (`observation_manager.py`, metodo `compute`) | chiama la funzione di ogni voce, aggiunge il rumore, concatena in ordine: il vettore d'ingresso |
| `actions` | `ActionManager` (`action_manager.py`) | smista le uscite della rete tra i termini d'azione; `total_action_dim` = somma delle loro dimensioni = numero di uscite |
| `rewards` | `RewardManager` | calcola il punteggio (somma pesata) |
| `terminations`, `events`, `commands` | i rispettivi manager | fine episodio, disturbi, comandi |

**Come si arriva ai numeri 73 e 14**: l'ambiente crea i manager; il manager delle osservazioni sa quanto è lungo il vettore, quello delle azioni calcola `total_action_dim`; `vecenv_wrapper.py` (riga 21) li copia (`num_actions`); con quei numeri `rsl-rl` costruisce la rete. **Nessun file di configurazione contiene scritto 73 o 14**: cambiando la ricetta, le dimensioni cambiano da sole. Il manager delle azioni controlla la forma (`action_manager.py` riga ~160, errore «Invalid action shape» se non coincide).

La ricetta cita il **nome** della funzione (`func=mdp.joint_vel_rel`), non il codice. Le funzioni stanno in `mdp/observations.py`, `mdp/rewards.py`. Per una voce nuova si scrive la funzione in un proprio file (es. `arm_trajectory.py`) e la ricetta ne cita il nome. In sintesi: la ricetta dice **cosa**, i manager fanno **come**.

## 9. Più compiti, VLA e gerarchie (spiegazione concettuale, 2026-12-18; conoscenza generale, NON verificata su questo progetto)

**Domanda**: per compiti diversi (raccogliere calze, stringere la mano) servono più policy o una grande? Dove entrano i VLA?

- **Skill** = una capacità (camminare, afferrare, salutare). **VLA** (Vision-Language-Action) = una rete grande che riceve immagini della telecamera + una frase («raccogli la calza») e produce azioni.
- Le stesse tre opzioni della sezione 7 (policy separate / una sola / ibrido) valgono qui. Nella pratica attuale i sistemi sono **a strati**: sotto, policy veloci e specializzate; sopra, un livello lento che capisce la scena e il linguaggio e dice cosa fare.
- I compiti sono di natura diversa: locomozione/equilibrio = 50 Hz, solo sensori interni, RL in simulazione (il nostro caso). Manipolazione di oggetti deformabili (calze) e contatto con persone = serve la visione, è difficile da simulare, di solito si usa **imitazione di dimostrazioni** (teleoperazione), non RL puro.
- Come un VLA «comanda» il robot: produce **azioni** a bassa frequenza (circa 5-10 Hz, spesso in blocchi di passi futuri), che sono (a) bersagli per braccia/mani, oppure (b) comandi di alto livello per una policy sotto (es. velocità vx,vy,wz, «vai là», «scegli la skill X»). Sotto, una policy veloce (50 Hz o più) e i PD dei motori eseguono. Schema tipico a due sistemi (es. Figure Helix, NVIDIA GR00T: da riverificare prima di citarli).
- **Collegamento col nostro progetto**: l'ingresso `command` della policy di camminata e i bersagli delle braccia (architettura 3: braccia pilotate da fuori) sono **esattamente le interfacce dove si innesterebbe un livello superiore**. Oggi ci sta un generatore / il saluto; domani potrebbe esserci una policy di manipolazione o un VLA. Il `TargetGuard` (safety.py) resta lo strato di sicurezza tra il livello alto e i motori.
- **Limite del nostro modello R1**: 5 giunti per braccio (spalla 3, gomito, polso roll), nessuna mano. Così com'è non può raccogliere calze; la stretta di mano è fattibile solo in modo semplificato (da verificare se esistono varianti di R1 con mani).

### 9.1 Orchestratore di skill e disegno delle ricompense (flessioni come esempio) [concettuale, non verificato su questo progetto]

**Più policy + un livello alto («orchestratore»)**: sì, è un'architettura reale. Sotto: policy specializzate (camminata, braccia, saluto...). Sopra: un livello che sceglie quale attivare e con quali parametri (comando vx,vy,wz; bersagli braccia). Problemi tipici: (1) **passaggio di consegne**: al momento dello scambio il robot deve trovarsi in uno stato simile a quelli visti dalla policy successiva in training, altrimenti si comporta in modo imprevedibile; (2) sicurezza tra livello alto e motori (`TargetGuard`); (3) frequenze diverse.

**Come si sceglie cosa premiare**: non esiste un catalogo di «posizioni standard». Tre fonti:
1. **Ragionamento fisico del progettista**: si traduce il compito in grandezze misurabili in simulazione (altezza del busto, angolo dei gomiti, contatti) e si scrivono funzioni che le premiano. È ciò che fa il task di camminata.
2. **Movimento di riferimento da imitare** (motion capture, animazione, video umano adattato al robot): la ricompensa misura quanto la posa del robot somiglia alla posa di riferimento in ogni istante. Le «posizioni standard» arrivano dai dati.
3. **Iterazione**: si guarda cosa fa la rete, si scoprono scorciatoie e si correggono le ricompense.

**Esempio flessioni (bozza)**: premio per busto orizzontale; altezza del busto che segue un bersaglio periodico h(t) (giù/su) oppure bonus ogni ripetizione completata (stato: sotto z_basso poi sopra z_alto); penalità per ginocchia/petto a terra e cadute; penalità su azioni a scatti e coppie. Serve una **fase/clock** o la velocità verticale tra gli ingressi, altrimenti la rete non sa se sta scendendo o salendo. Cambiano anche: reset (partenza in posizione di plank), terminazioni, comando (numero di ripetizioni). Scorciatoie probabili: tremare invece di fare ripetizioni, farle sulle ginocchia, scivolare. Fattibilità fisica su R1 da verificare (gomito/polso 33 N·m, spalle 60, nessuna mano).
