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

## 6b. Possibili passi successivi
1. Provare la robustezza: ~~spinte~~ (fatte, 6c), massa del braccio aumentata, ritardo delle azioni (`--action-delay` esiste nel controllore di base).
2. Se non regge: training con braccio destro a movimento casuale e premio `pose` allentato su quei giunti (circa 2 ore sulla GPU di questa macchina, [stima dalla guida principale]).
3. Solo dopo: ragionare sul robot reale.
