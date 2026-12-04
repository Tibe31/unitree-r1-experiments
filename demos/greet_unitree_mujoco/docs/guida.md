# Guida del progetto «saluta la persona» (simulazione con DDS)

Progetto **isolato** dentro `unitree-r1-experiments` (cartella `demos/greet_unitree_mujoco/`), nato per studiare la physical AI con un esempio concreto e verificabile in laboratorio: **un robot umanoide R1 sospeso riconosce una persona con la camera e la saluta**, con simulatore e controllore in processi separati che comunicano solo via DDS, come con il robot vero.

**Come leggere questa guida**
- Convenzioni: **[verificato]** = provato in simulazione; **[non verificato]** = ipotesi o letto da fonti; nessuna prova sul robot reale.
- `G32.1` = sezione 32.1 della **guida principale** (`docs/guida_unitree_r1_rl.md`, camminata, policy, cliente); `sezione G30` = sezione 30 della stessa.
- Le parti 1 e 2 erano le sezioni 33 e 34 della guida principale, spostate qui il 2026-12-02 (testo invariato salvo percorsi e rimandi). La parte 3 racconta il riordino.

## Parte 0. DDS in breve [verificato dal codice di questo progetto]
- **Topic (argomento):** un canale con un nome (es. `rt/lowstate`) e un **tipo** di messaggio. Non c'è un server che lo crea: **nasce quando un programma lo dichiara** come editore (*publisher*) o sottoscrittore (*subscriber*). L'ordine di avvio non conta; due programmi comunicano se hanno stesso nome, stesso tipo e stesso **dominio**.
- **Dominio e interfaccia:** `ChannelFactoryInitialize(1, "lo")`, una volta per processo: dominio 1 (separatore logico) sull'interfaccia `lo` (stesso computer). Con `lo` il multicast è disattivato (avviso nei log) ma la scoperta reciproca funziona.
- **Sbagliare una lettera del nome non dà errore:** si crea un canale nuovo e il programma resta in attesa. Per questo il controllore aspetta il primo `rt/lowstate` e lo dice.
- **Argomenti Unitree** (nomi in `unitree_mujoco/simulate_python/unitree_sdk2py_bridge.py`): `rt/lowstate` (il bridge pubblica, il controllore legge), `rt/lowcmd` (il controllore pubblica, il bridge legge), `rt/sportmodestate`, `rt/wirelesscontroller`. **Argomenti nostri:** `rt/head_camera/jpeg` (simulatore → controllore) e `rt/head_camera/annotated` (controllore → finestrina), definiti in `camera_msg.py`. Gli argomenti della camera vera sono ignoti (G32.1).
- **Un solo editore di `rt/lowcmd`:** il bridge calcola la coppia dall'ultimo messaggio ricevuto e ogni messaggio contiene tutti i motori.

## Glossario (spostato dalla guida principale)
| Termine | Significato |
|---|---|
| **YOLO** | Famiglia di rilevatori di oggetti per immagini (qui `yolo11n` di ultralytics, addestrato su fotografie vere, classe "person"). Restituisce riquadri con classe e confidenza. Licenza non verificata (sezione 1.4). |
| **Riquadro (bounding box)** | Rettangolo con cui un rilevatore indica dove sta un oggetto nell'immagine; la sua altezza relativa è usata nella demo come misura di "vicinanza" (sezione 1.1). |
| **Corpo `mocap` (MuJoCo)** | Corpo senza fisica la cui posizione si imposta direttamente scrivendo `data.mocap_pos`; usato per far camminare la persona nella scena (parte 1). |
| **MjSpec** | Interfaccia Python di MuJoCo per modificare un modello in memoria (aggiungere camere, corpi, togliere giunti) senza toccare i file XML (sezione 1.3). |
| **Foro stenopeico (pinhole)** | Modello di camera di MuJoCo: nessuna distorsione né fisheye, solo un campo visivo verticale. La camera reale ha 146°×124° con ottica propria (sezione G32.4). |

---

## Parte 1. Demo in simulazione: il robot sospeso saluta una persona riconosciuta da YOLO (2026-12-02)

Codice: `greet_demo.py` e `robot_pd.py` (cartella `demos/greet_person/`, **rimossa il 2026-12-02**, vedi la parte 3); `scene_builder.py` e `make_cutout.py` sono ora in questa cartella. Richiesta dell'utente: robot sospeso (nessun problema di equilibrio), una persona nel mondo virtuale, YOLO per trovarla, saluto quando la riconosce, un ambiente con la persona e uno senza per verificare riconoscimento e saluto. **Tutto in simulazione, nessuna prova sul robot reale; il simulatore non è `unitree_mujoco` ma uno script a parte** (vedi 1.8).

### 1.1 Architettura (nessun reinforcement learning)
1. **Percezione:** camera simulata sulla testa → YOLO (`yolo11n`, solo classe "person") a 10 Hz.
2. **Decisione:** macchina a stati `IDLE → WAVING → COOLDOWN`. Si saluta se per 3 fotogrammi consecutivi c'è una persona con confidenza ≥ 0,5, riquadro alto ≥ 25% dell'immagine e centro nel 20%-80% della larghezza. Si saluta **una volta sola per presenza**: si ri-arma dopo 15 fotogrammi (1,5 s) senza persona.
3. **Azione:** traiettoria programmata del braccio destro (alzata 0,8 s, saluto 3,0 s, abbassamento 0,8 s), giunti comandati con la stessa legge del bridge, `tau = kp (q_target − q) − kd dq`, a ogni passo di fisica (0,002 s). Posa di default e guadagni sono letti dai metadati dell'ONNX; i 5 giunti extra (`waist_pitch`, polsi pitch/yaw) sono tenuti a 0 come in `EXTRA_JOINTS`.

### 1.2 Ambiente Python separato (non tocca gli altri due)
`~/workspace/greet_venv` (Python 3.11): `mujoco 3.16.0`, `torch 2.15.0+cpu`, `ultralytics 8.4.225`, `opencv-python-headless 5.1.0`, `onnxruntime`. Pesi YOLO scaricati da GitHub (`yolo11n.pt`, `yolo11n-seg.pt`) in `weights/`.

### 1.3 La scena [verificato]
- **Robot sospeso:** nel modello compilato con `MjSpec` si elimina il giunto libero del bacino e si porta il bacino da 0,74 a 0,86 m (+0,12 m): il bacino è **fissato rigidamente** al mondo e i piedi non toccano terra (non è la band elastica con molla del simulatore: più semplice, più rigido).
- **Camera della testa:** la posizione reale non è nota: **stima** a (0,095; 0; 0,37) m nel sistema di `torso_link`, cioè a 1,279 m da terra, guarda in avanti (+x), campo visivo verticale 75° (la camera vera ha 124°, ma MuJoCo è a foro stenopeico). **Errore trovato e corretto:** a (0,06; 0; 0,37) la camera era *dentro* la mesh della testa e vedeva solo bianco; la mesh della testa arriva a x = 0,086 (misurato dai vertici), quindi la camera è stata messa subito davanti.
- Camere extra solo per vedere: `overview` (laterale) e `closeup` (davanti, di lato).

### 1.4 La persona [verificato]
| Scenario | Cos'è | YOLO (confidenza massima a 2,2 m) |
|---|---|---|
| `persona` | **cartello con foto** (ritaglio PNG di una persona a figura intera, alto 1,75 m, grigio uniforme dietro) rivolto al robot, che entra da lato e si ferma davanti | **person 0,94** |
| `manichino` | figura 3D di capsule/ellissoidi/sfere alta ~1,72 m (testa, volto, busto, braccia, gambe, scarpe) | **non riconosciuto**: "baseball bat" 0,44 e 0,32, "chair" 0,12 (soglia 0,05) |
| `vuota` | nessuna persona | nessun rilevamento (soglia 0,05) |
| `oggetti` | appendiabiti con "cappotto", sedia, pianta | solo "wine glass" 0,12, "chair" 0,07, "sports ball" 0,06; **nessuna persona** |
- **Risultato rilevante per il sim-to-real:** un rilevatore addestrato su foto vere **riconosce solo di rado una persona renderizzata in modo semplice** (0 fotogrammi su 160 sopra la soglia in questa demo; 2 su 260, con confidenza massima 0,61, nell'esperimento della parte 2: riconoscimento intermittente, non nullo). Per validare la pipeline serve una persona con aspetto fotografico: da qui il cartello con foto. È una persona **piatta e rigida** (nessuna animazione, si sposta strisciando), quindi non prova la robustezza a pose e movimenti.
- Il ritaglio si ottiene con `make_cutout.py` (modello di segmentazione di YOLO). MuJoCo **ignora la trasparenza** della texture: la persona è appoggiata su sfondo grigio uniforme.
- **Avvertenza:** la foto di prova è l'immagine `bus.jpg` inclusa in ultralytics (persone vere). Resta in `assets/`, che è in `.gitignore`: **non va nel repo né mostrata al cliente**. Per il cliente serve la foto di una persona che ha dato il consenso. La licenza di ultralytics (per quanto ricordo AGPL-3.0, con licenza commerciale a pagamento) **non è stata verificata**.

### 1.5 Il saluto [verificato: pose provate e misura]
- Con la posa di default la mano sta sotto la spalla (polso z = 0,80 m, spalla 1,11 m). Sono state provate **13 pose** in simulazione, leggendo le quote del polso e guardando le immagini. Con l'omero orizzontale (`shoulder_pitch` ≈ −1,0…−1,6) il polso arriva al massimo a 1,00-1,16 m, cioè alla spalla o poco sopra; alzando l'omero (`shoulder_pitch` ≤ −2,0) il polso sale a 1,20-1,44 m. Il braccio del robot è corto (spalla-gomito circa 0,19 m).
- Posa scelta: `shoulder_pitch −2,2`, `shoulder_roll −1,2`, `shoulder_yaw 0`, `elbow 0,9`, `wrist_roll 0`, più un'oscillazione a 1,5 Hz di gomito (±0,45) e polso (±0,5). Nella demo il polso arriva **al massimo 0,245 m sopra la spalla** (misurato) e **la mano resta fuori dal campo della camera**: la posa `pitch −2,0 / roll −0,6 / elbow 1,5` portava invece la mano sul bordo dell'immagine (pixel x = 624 su 640), e quelle con roll ≤ −1,0 la tenevano fuori.
- Segno dei giunti (verificato guardando le immagini): `shoulder_pitch` negativo porta il braccio in avanti e in alto; `shoulder_roll` negativo lo porta verso l'esterno (lato destro).

### 1.6 Risultati [una esecuzione per scenario, 16 s simulati, 160 fotogrammi YOLO a 10 Hz]
Comando: `python -u greet_demo.py --scenario tutti` (persona a 2,2 m; parte a 2 s da y = −3,5 m, 0,8 m/s, si ferma davanti a 6,4 s).
| Scenario | Atteso | Saluti | Primo rilevamento | Corpo in campo (verità a terra) | Latenza | Conf. max | Mano sopra la spalla | Esito |
|---|---|---|---|---|---|---|---|---|
| persona | 1 saluto | 1 | 4,8 s | 3,8 s | 1,2 s | 0,94 | 0,24 m | **OK** |
| manichino | 1 saluto | 0 | – | 3,8 s | – | 0,00 | 0,00 | **FALLITO** (YOLO non lo riconosce) |
| vuota | nessuno | 0 | – | – | – | 0,00 | 0,00 | OK |
| oggetti | nessuno | 0 | – | – | – | 0,00 | 0,00 | OK |
- "Latenza" = tempo tra l'ingresso nell'immagine dell'asse del corpo (testa, bacino, piedi: informazione che in simulazione si conosce) e l'inizio del saluto. **Include** l'attesa che la persona arrivi nella zona centrale dell'immagine e i 3 fotogrammi di conferma (0,3 s): non è il tempo di reazione di YOLO.
- YOLO su **CPU** (portatile): mediana circa 27 ms per immagine; ogni scenario da 16 s simulati dura circa 18-21 s reali, incluso rendering e YOLO.
- Le immagini sono salvate in `out/<scenario>/` della demo a script unico (cartella rimossa il 2026-12-02).

### 1.7 Variazione della distanza (scenario `persona`, `--distance`)
| Distanza | Esito | Note |
|---|---|---|
| 1,2 m | OK | primo rilevamento 5,7 s; i piedi non entrano mai nell'immagine, quindi non c'è "corpo in campo" |
| 1,6 m | OK | 5,3 s; idem |
| 2,2 m | OK | 4,8 s |
| 3,0 m | OK | 4,2 s, latenza 1,6 s |
| 4,0 m | OK | 3,5 s; la persona è nel campo fin dall'inizio (la latenza di 3,7 s non è significativa) |
| 5,0 m | **FALLITO** | YOLO la vede (0,87) ma il riquadro è alto il 23% dell'immagine, **sotto la nostra soglia del 25%** |
| 6,5 m | **FALLITO** | YOLO la vede (0,82), riquadro 18%, sotto la soglia |
Il limite oltre 4,5 m è quindi del **parametro `MIN_BOX_H`** (che definisce "abbastanza vicina"), non di YOLO. Nessuna prova con luce, sfondo o abbigliamento diversi, né con persone diverse.

### 1.8 Cosa NON è dimostrato
- Nessuna prova sul robot reale, né con la camera reale (flussi non accessibili: da chiarire con Unitree, G32.1). Posizione della camera stimata; campo visivo più stretto di quello reale; immagini simulate molto più pulite delle reali.
- Il robot è **sospeso rigidamente**, non appeso alla band né a un gantry reale: i dettagli dinamici del sostegno non sono simulati.
- La demo **non usa DDS né il nostro controllore** (`rt/lowcmd`, `rt/lowstate`), e non gira dentro `unitree_mujoco`: è uno script a parte con la stessa legge PD. Integrarla nel simulatore vero richiederebbe di far produrre le immagini al simulatore (thread, DDS o memoria condivisa) e di mandare i comandi del braccio su `rt/lowcmd`.
- Il saluto non è stato provato **con la policy di camminata attiva** (mantenere l'equilibrio con il braccio che si muove: la policy comanda anche i bracci, quindi servirebbe una sovrascrittura o un nuovo training; non verificato).
- Una sola esecuzione per scenario (la simulazione è deterministica ma questo non è stato verificato con ripetizioni); persona piatta, rigida, una sola foto; un solo modello YOLO (`yolo11n`) su CPU.
- Misura del tempo di reazione reale (camera → decisione → motori) non fatta.

### 1.9 Errori incontrati e correzioni
| Problema | Causa | Correzione |
|---|---|---|
| Immagine della testa tutta bianca | camera dentro la mesh della testa | camera spostata davanti (x = 0,095 m), vedi 1.3 |
| YOLO non vede il manichino | rilevatore addestrato su foto, figura troppo semplice | cartello con foto per validare la pipeline; il manichino resta come caso negativo documentato |
| MuJoCo ignora la trasparenza della texture | limite del motore | sfondo grigio uniforme dietro la persona |
| Latenza negativa (−0,2 s) | il saluto partiva con la persona tagliata sul bordo dell'immagine | aggiunto il requisito "centro del riquadro nel 20%-80% della larghezza" |
| `render cannot be called after close` | renderer chiuso prima dell'ultimo fotogramma | chiusura spostata dopo |
| Esito "OK" per il manichino non riconosciuto | avevo messo "nessun saluto" come atteso per il manichino | il manichino è una persona: atteso "1 saluto", esito FALLITO |
| Mano sul bordo dell'immagine con alcune pose | braccio troppo vicino al centro | posa con braccio più aperto e più alto, vedi 1.5 |
| Fallimento a 5 m attribuito a YOLO | in realtà dipendeva dalla soglia `MIN_BOX_H` | verificato misurando confidenza e altezza del riquadro, vedi 1.7 |

### 1.10 Prossimi passi possibili
1. Integrare camera e saluto in `unitree_mujoco` con DDS (`rt/lowcmd`) per arrivare a un'architettura più vicina a quella del robot reale.
2. Misurare più ripetizioni e più persone/abbigliamenti/luci, con una foto di una persona con consenso.
3. Provare il saluto con la policy di camminata attiva (robot non sospeso, braccio che si muove).
4. Chiarire con Unitree l'accesso alla camera, la variante ordinata e il calcolo a bordo (G32.1, G32.2).
5. Valutare la licenza di YOLO (e di eventuali modelli SMPL) per un uso commerciale.

---

## Parte 2. La demo "saluta la persona" dentro l'architettura DDS di unitree_mujoco (2026-12-02)

Codice: `demos/greet_unitree_mujoco/` (`greet_sim.py`, `greet_controller.py`, `camera_msg.py`, `run_experiment.sh`, `summarize.py`, `README.md`). Richiesta dell'utente: integrare camera, saluto e persona in `unitree_mujoco`, come esperimento separato. **Tutto in simulazione; nessuna prova sul robot reale.**

### 2.1 Architettura [verificato]
Due processi che comunicano **solo via DDS** (dominio `1`, interfaccia `lo`, come `unitree_mujoco/config.py`):
1. **Simulatore** `greet_sim.py` (ambiente `unitree_sdk2_python/.venv`): riusa **senza modificarli** `config.py` e `UnitreeSdk2Bridge` di `~/workspace/unitree_mujoco/simulate_python` (una sottoclasse `Bridge` registra solo il tempo del primo `LowCmd`). Non usa `unitree_mujoco.py` (nessun file del repo di Unitree è stato toccato): al suo posto c'è un ciclo analogo con `timestep = 0,005` (`config.SIMULATE_DT`) e passo reale-tempo, che carica la scena di `scene_builder.py` (robot sospeso con bacino fisso, camera `head_cam`, persona). Un thread a parte renderizza la camera a 10 Hz su una **copia** dei dati (`mj_copyData`) e pubblica il JPEG; la persona (corpo `mocap`) parte 6 s di simulazione dopo il **primo** `LowCmd`, così il tempo di caricamento di YOLO non conta.
2. **Controllore** `greet_controller.py` (ambiente `greet_venv`): ascolta `rt/lowstate` e la camera, pubblica `rt/lowcmd`. Un thread di **percezione** (JPEG → YOLO `yolo11n`, solo "person" → macchina a stati della sezione 1.1) e un thread di **controllo** a 200 Hz (come `r1_velocity_policy_controller.py`: `RecurrentThread`, `mode = 1`, CRC) che invia **tutti** i giunti: dalla posa corrente alla posa di default in 3 s (`smoothstep`), poi il default; durante il saluto il braccio destro segue `arm_wave.wave_pose`. I 5 giunti extra sono tenuti a 0 come in `EXTRA_JOINTS`. Posa, guadagni e nomi dei giunti vengono dall'ONNX.
- **Un solo editore di `rt/lowcmd`** [dal codice del bridge]: `LowCmdHandler` calcola la coppia dall'ultimo messaggio ricevuto, che contiene tutti i motori; due processi che pubblicano porzioni diverse si sovrascriverebbero. Perciò il controllore che saluta deve comandare anche le gambe.
- **Argomento nuovo `rt/head_camera/jpeg`**, tipo IDL nostro `CameraImage_` (`stamp` di simulazione, `wall` orologio reale, `width`, `height`, `jpeg: sequence[uint8]`). Non è un argomento Unitree: **per la camera vera non è noto né l'argomento né il formato** (G32.1).
- Provato prima da solo: pubblicazione e lettura di 10 messaggi da 19 KB nello stesso processo, 10 su 10 ricevuti, byte identici, ritardo mediano 2,4 ms.

### 2.2 Ambiente [verificato]
- Simulatore: `unitree_sdk2_python/.venv` (ha `unitree_sdk2py`, `pygame`, `opencv`). Controllore: `~/workspace/greet_venv`, a cui sono stati aggiunti `unitree_sdk2py` (installato **editable**, `--no-deps`) e `cyclonedds==0.10.2` (`uv` non è nel PATH delle shell non interattive: `export PATH=$HOME/.local/bin:$PATH`).
- **Rendering in WSL:** funziona il backend predefinito di MuJoCo (passa dal display di WSLg, `DISPLAY=:0`); `MUJOCO_GL=egl` **fallisce** (errore EGL) e `osmesa` non è installato. Quindi l'esperimento richiede il display di WSLg anche senza finestra.

### 2.3 Risultati [una esecuzione per scenario; la persona anche ripetuta 3 volte]
Comando: `./run_experiment.sh tutti` (persona a 2,2 m, 24 s di simulazione dopo il primo `LowCmd`). I tempi sono in secondi di simulazione dopo il primo `LowCmd`.
| Scenario | Atteso | Saluti decisi | Primo rilevamento | Corpo in campo (verità a terra) | Braccio alzato nel simulatore | Conf. max | Immagine → comando | Esito |
|---|---|---|---|---|---|---|---|---|
| persona | 1 saluto | 1 | 8,86 | 7,76 | 9,70 | 0,95 | 56 ms | **OK** |
| manichino | 1 saluto | 0 | 9,04 | 7,74 | – | 0,61 | – | **FALLITO** |
| vuota | nessuno | 0 | – | – | – | 0,00 | – | OK |
| oggetti | nessuno | 0 | – | – | – | 0,00 | – | OK |
- "**Braccio alzato nel simulatore**" = istante in cui il polso supera di 5 cm la spalla, letto dal simulatore stesso: è la prova che il comando passato via DDS ha mosso davvero il braccio. Massimo misurato: polso 0,246 m sopra la spalla. Il controllore e il simulatore concordano: un saluto, un'alzata del braccio.
- **Ripetizioni della persona** (3 esecuzioni indipendenti): 1 saluto ogni volta, primo rilevamento a 8,84 / 8,82 / 8,89 s, braccio alzato a 9,67 / 9,64 / 9,72 s, immagine → comando 35 / 41 / 47 ms. Le esecuzioni non sono identiche (thread in tempo reale) ma l'esito non è cambiato.
- **Con la finestra di MuJoCo aperta** (`--viewer`): funziona, 1 saluto, braccio alzato a 9,99 s; la camera scende a circa 5 Hz (158 immagini in 30 s, render + JPEG 143 ms mediana).
- **Correzione su una frase della parte 1:** il manichino non è "mai" riconosciuto. Nella demo della parte 1 (script a parte) 0 fotogrammi su 160 superavano la soglia; in questo esperimento (JPEG, persona in movimento) **2 fotogrammi su 260** superano 0,5 (max 0,61, con il riquadro solo sul busto): **riconoscimento intermittente**, insufficiente per i 3 fotogrammi consecutivi richiesti. L'esito FALLITO resta, ma dipende anche dalla soglia di conferma.

### 2.4 Tempi e prestazioni [misurati, su questa macchina]
| Misura | Valore |
|---|---|
| Velocità del simulatore | 24 s simulati in circa 29,5 s reali (circa **81%** del tempo reale), con camera e YOLO attivi |
| Immagini pubblicate | circa 9,5 Hz senza finestra (target 10 Hz), circa 5 Hz con la finestra |
| Render + JPEG (qualità 90) | 94-104 ms mediana (143 ms con la finestra): per questo il ciclo non arriva a 10 Hz |
| Trasporto DDS dell'immagine (stesso computer) | mediana 0,6-0,7 ms (massimo 29 ms nella prima esecuzione) |
| Decodifica JPEG | 0,7 ms |
| YOLO su CPU, dentro il controllore | 38-46 ms mediana (più dei 27 ms della demo a script unico: la CPU è condivisa con il simulatore) |
| Immagine → decisione di salutare | 35-56 ms (dalla pubblicazione dell'immagine che completa i 3 fotogrammi al comando) |
| Immagini scartate | circa 11 per esecuzione, all'avvio (la prima inferenza di YOLO dura fino a 1,8 s) |
- **Conseguenza dell'81%:** il saluto è temporizzato con l'orologio reale del controllore (4,6 s), quindi in tempo di simulazione dura circa 3,7 s. I tempi di simulazione e quelli reali non coincidono: le misure sopra dichiarano quale usano.
- Questi tempi **non sono rappresentativi del robot reale** (altro calcolo, altra rete, camera vera).

### 2.5 Cosa NON è dimostrato
- Nessuna prova sul robot reale; l'argomento della camera, il formato e il percorso delle immagini sono nostri. YOLO gira su CPU di un portatile, non su un Jetson.
- Il robot è **sospeso rigidamente** (bacino fisso, non la band elastica con molla del simulatore originale: `ElasticBand` e joystick non sono usati) e il saluto è **in anello aperto**: nessuna policy di camminata attiva. **Non è stato provato il saluto con la policy che cammina** (la policy comanda anche le braccia: servirebbe una sovrascrittura o un nuovo training).
- La persona è un cartello piatto e fermo con una foto (persone vere, solo uso locale); un'esecuzione per scenario (tre ripetizioni solo per la persona); un solo modello YOLO; nessuna prova con luce, sfondo, abbigliamento o persone diverse.
- Il simulatore gira a circa l'81% del tempo reale (circa 79% con la finestra): nessuna prova con ritardi di rete reali o jitter.

### 2.6 Errori incontrati e correzioni
| Problema | Causa | Correzione |
|---|---|---|
| `uv: command not found` | `uv` non è nel PATH delle shell non interattive | `export PATH=$HOME/.local/bin:$PATH` |
| `UnboundLocalError: ... 'mujoco'` | `import mujoco.viewer` dentro `main()` rende `mujoco` una variabile locale | `import mujoco.viewer as mjv` |
| Rendering con `MUJOCO_GL=egl` | errore EGL in WSL | si usa il backend predefinito (display di WSLg) |
| Un saluto contato più volte | il polso oscilla attorno alla soglia di 5 cm | isteresi: si riarma sotto −5 cm |
| Frase "manichino non riconosciuto" | basata su una sola immagine ferma | corretta in 2.3: riconoscimento intermittente |

### 2.7 Come si lancia
```bash
cd ~/unitree-r1-experiments/demos/greet_unitree_mujoco
./run_experiment.sh tutti                       # tabella finale
./run_experiment.sh persona --viewer            # con la finestra
OUT_ROOT=out_prova ./run_experiment.sh persona  # cartella dei risultati diversa
```
Vedi il `README.md` della cartella per i due terminali a mano.

### 2.8 Prossimi passi possibili
1. Saluto **con la policy di camminata attiva** (robot non sospeso): sovrascrivere le azioni delle braccia o riaddestrare con le braccia comandate dall'esterno, e misurare l'inclinazione del busto.
2. Riprodurre i difetti della rete e dei sensori reali: ritardo e jitter dell'immagine, perdita di messaggi, frequenza più bassa.
3. Camera vera: chiarire con Unitree argomento, formato e accesso (G32.1), poi sostituire `rt/head_camera/jpeg`.
4. Cambiare dominio e interfaccia per il robot reale (sezione G30: dominio `0`, nome dell'interfaccia di rete) e rivedere `mode_machine`/`EXTRA_JOINTS`.
5. Più persone, luci e abbigliamenti; una foto di una persona con consenso per le prove con il cliente.

### 2.9 Cosa fanno gli script, a parole (richiesta dell'utente: "così non si capisce nulla")
Due persone in stanze diverse che si parlano solo per lettera. **Il simulatore** (`greet_sim.py`) è il mondo finto: costruisce la stanza con il robot appeso, la persona e la camera sulla testa; fa scorrere la fisica 5 ms alla volta applicando gli ultimi ordini ricevuti; scatta 10 foto al secondo, le comprime in JPEG e le spedisce; muove la persona (parte 6 s dopo il primo ordine, cammina fino davanti al robot). Tiene un diario con due verità a terra: quando la persona è tutta in campo e quando il braccio si alza davvero. **Il controllore** (`greet_controller.py`) è il cervello e fa due lavori in parallelo: i *muscoli* (200 volte al secondo dice a tutti i motori dove stare: prima la posa di riposo, poi il braccio destro che saluta quando serve) e gli *occhi* (a ogni foto chiede a YOLO se c'è una persona; la accetta se è abbastanza sicura, grande e al centro; con 3 foto di fila decide di salutare, una volta per presenza). Se è in ritardo scarta le foto vecchie. I due processi sono separati perché col robot vero il cervello parlerà solo con messaggi; e c'è un solo programma che pubblica i comandi, perché due si sovrascriverebbero. `camera_msg.py` definisce il formato della "lettera" con la foto (nostro, non della camera vera).

### 2.10 Da dove viene il mondo virtuale e come si aggiungono camera e persona [verificato dal codice]
`scene_builder.py` **non copia** un mondo generato prima: apre lo **stesso** `unitree_robots/r1/scene.xml` che usa `unitree_mujoco` (`config.ROBOT_SCENE`) con `MjSpec.from_file`, modifica la copia **in memoria** e la compila; nessun XML nuovo su disco, nessun file di Unitree toccato. Passi di `build()`:
1. **Robot sospeso:** si cancellano i giunti di tipo libero (`mjJNT_FREE`, il giunto che lascia muovere il bacino) e il corpo `pelvis` viene alzato di 0,12 m: senza giunto resta fisso nel mondo.
2. **Camera sulla testa:** `spec.body("torso_link").add_camera()` la **aggancia al corpo `torso_link`**, quindi si muove con il busto. Posizione stimata (0,095; 0; 0,37) nel sistema del busto, orientata in avanti con `quat_from_axes`, campo visivo verticale 75°. Altre due camere (`overview`, `closeup`) sono agganciate al **mondo** (`spec.worldbody.add_camera()`), fisse, solo per guardare.
3. **Persona:** `spec.worldbody.add_body()` crea un corpo nuovo con `mocap = True`: la sua posizione non è calcolata dalla fisica ma scritta da noi in `data.mocap_pos` a ogni passo. Il **manichino** è un insieme di forme (ellissoidi, sfere, capsule) aggiunte con `body.add_geom()`. La **persona da foto** è un solo `geom` a scatola sottile (0,8 cm) con una **texture** (`spec.add_texture()` + `spec.add_material()`) fatta dal ritaglio PNG; MuJoCo ignora la trasparenza, quindi il ritaglio è appoggiato su grigio. Tutti i geom hanno `contype = conaffinity = 0` (nessuna collisione). Gli **oggetti-esca** sono forme fisse attaccate al mondo.
4. `spec.compile()` produce il modello e `MjData(model)` lo stato.

### 2.11 La finestrina della camera con i riquadri di YOLO [verificato in simulazione]
- Codice: `camera_viewer.py` (ambiente di `unitree_sdk2_python`). La finestra è disegnata con **pygame**, non con `cv2.imshow` (vedi sotto: errore Qt); OpenCV serve solo per decodificare il JPEG. Il **controllore** pubblica su un secondo argomento **nostro**, `rt/head_camera/annotated`, la stessa immagine con i riquadri disegnati (**verde** = persona valida, **arancione** = scartata dal filtro di confidenza/altezza/zona, con la confidenza), le due righe della zona centrale (20% e 80%) e una riga di stato ("in attesa" / "SALUTA" / "saluto fatto", rilevamenti di fila x/3). La finestrina si sottoscrive, mostra e scrive in basso tempo simulato e **ritardo totale** (scatto → finestra). È un osservatore: non influenza l'esperimento.
- Uso: `VIEW=1 ./run_experiment.sh persona` (finestra su WSLg), oppure da sola `camera_viewer.py` (`--raw` per le immagini senza riquadri, `q`/`Esc` per chiudere). `VIEW=save` salva un fotogramma ogni 15 in `out*/<scenario>/viewer/` senza aprire nulla.
- Prove: (1) `VIEW=save`, persona: 242 immagini ricevute, esito invariato (1 saluto OK); riquadro verde con confidenza 0,93-0,94, ritardo mostrato 48-70 ms. (2) **Finestra vera** (`VIEW=1` insieme a `--viewer`, durata 30 s): finestra 640x480 aperta con driver grafico `x11` (WSLg), 159 immagini ricevute, esito OK (1 saluto). Il contenuto della finestra non è stato guardato da me: è lo stesso delle immagini salvate; che si apra l'ha confermato il log, non lo schermo.
- **Errore incontrato:** la prima versione usava `cv2.imshow` e si chiudeva con `qt.qpa.plugin: Could not load the Qt platform plugin "xcb"`. Causa (verificata con `ldd` sul plugin `libqxcb.so` di `cv2`): mancano le librerie di sistema `libSM.so.6` e `libICE.so.6`. Si risolverebbe con `sudo apt install libsm6 libice6` (non fatto); si è preferito `pygame`, già presente nell'ambiente e già usato dal simulatore di Unitree.
- Due alternative scartate: scegliere `head_cam` come camera del visualizzatore di MuJoCo (occupa tutta la finestra, non è un riquadro e non passa dal JPEG) e un riquadro *dentro* la finestra di MuJoCo (non previsto dal visualizzatore passivo, servirebbe un ciclo di rendering nostro: **ipotesi, non verificata**).
- Pulizia: dal controllore sono stati tolti `import threading`, la variabile `wave_end_wall` e l'istante di arrivo `t_recv` (mai usati); il codice dei tre file ha un commento su ogni riga.

---

## Parte 3. Riordino del 2026-12-02: progetto isolato [verificato]
Richiesta dell'utente: tenere **solo** l'esperimento che simula la comunicazione (tre processi via DDS), non la demo a script unico, e isolarlo con README, AGENTS e guida propri.
- **Spostati** in questa cartella da `demos/greet_person/`: `scene_builder.py` (costruisce il mondo), `make_cutout.py` (ritaglio della persona da una foto), `assets/` e `weights/` (locali, non nel repo).
- **Nuovo** `arm_wave.py`: la sola traiettoria del saluto (`smoothstep`, `wave_pose`, `RAISED`, `WAVE_TOTAL`), estratta da `robot_pd.py` e commentata riga per riga. Il resto di `robot_pd.py` (classe `RobotPD`: il PD dentro lo stesso processo) serviva solo alla demo a script unico ed è stato eliminato.
- **Eliminati:** `greet_demo.py` (demo a script unico, senza DDS), `robot_pd.py`, README e cartella `out/` di `greet_person/`, e le cartelle `out*/` dell'esperimento (contenevano immagini di persone vere). Backup di codice e testi fuori dal repo (scratchpad della sessione: non permanente).
- **Isolamento:** tolti i `sys.path.insert` verso `greet_person`; il controllore usa `weights/` locale e una **copia** dei metadati della policy in `data/r1_policy_lungo1.onnx` (845 KB: se ne usano solo nomi dei giunti, posa di default e guadagni). Restano dipendenze esterne solo da `~/workspace/unitree_mujoco` (scena `unitree_robots/r1/scene.xml`, `config.py`, bridge: in sola lettura) e dai due ambienti Python.
- **Risultati archiviati:** `results/2026-12-02/<prova>/<scenario>/{sim_log.json,controller_log.json}` (solo JSON, niente immagini).
- **Prova dopo il riordino** (`./run_experiment.sh tutti`): persona 1 saluto OK (primo rilevamento 8,89 s, braccio alzato 9,75 s, confidenza 0,95, immagine→comando 37 ms); vuota e oggetti 0 saluti OK; **manichino 0 saluti, FALLITO, con 0 rilevamenti** (nella prova della parte 2 erano 2 fotogrammi su 260, conf. max 0,61): il riconoscimento del manichino **varia da una prova all'altra**, a conferma che è inaffidabile.
- **Ambiente unico** (richiesta successiva dell'utente, 2026-12-02): `.venv/` dentro il progetto, per simulatore, controllore e finestrina, al posto dei due ambienti precedenti (`unitree_sdk2_python/.venv` per il simulatore e `~/workspace/greet_venv` per il controllore: le parti 1.2 e 2.2 li descrivono come erano). `requirements.txt` fissa le versioni, ottenute da `uv pip freeze` di `greet_venv` più `pygame==2.6.1` (richiesto dal bridge di Unitree e dalla finestrina), senza la versione non headless di opencv (due pacchetti opencv insieme si contrastano). L'SDK di Unitree è installato editable dal clone `~/workspace/unitree_sdk2_python`. Creazione con `uv venv` + `uv pip install -r requirements.txt --index-strategy unsafe-best-match` (con due indici `uv` considera solo il primo che contiene un pacchetto: errore `no version of certifi==...` senza quell'opzione). **Verificato:** import di tutti i pacchetti; `./run_experiment.sh tutti` (persona 1 saluto OK, 0 saluti con vuota e oggetti, manichino FALLITO come prima); `VIEW=1 ... --viewer` con finestra di MuJoCo e finestrina pygame (driver x11, 109 immagini, OK). L'ambiente pesa circa 1,7 GB (non nel repo). **Il vecchio `~/workspace/greet_venv` (1,8 GB) è stato eliminato** il 2026-12-02 (nessun processo lo usava e il nuovo `.venv` non ne dipende); `unitree_sdk2_python/.venv` resta, è del progetto principale.

---

## Parte 4. Cosa si è imparato producendo la GIF dimostrativa (2026-12-04) [misurato su questa macchina]
La GIF `docs/media/persona_demo.gif` (960x388, 104 fotogrammi, 12,3 s) è un **montaggio**, non una registrazione dello schermo: le immagini della vista esterna e quelle annotate dal controllore (le stesse della finestrina) sono state salvate dalla stessa esecuzione e abbinate per **tempo simulato**, poi riprodotte a 1x. Gli strumenti usati (script di composizione, opzioni di registrazione) sono stati **eliminati** dopo l'uso: non fanno parte del progetto. Restano questi risultati.
- **Una camera esterna va scelta guardando le immagini.** La camera `overview` originale era a 1,3 m dal punto d'ingresso della persona e non la inquadrava. Provate quattro posizioni (due davanti, due dietro al robot, tutte dall'alto): la migliore era **da dietro a destra** (-3,5; -3,0; 2,2 m, verso (1,1; -0,6; 0,9), FOV 45°): robot e persona entrambi interi, la persona entra dal bordo, la foto si vede dal lato giusto (la scatola con la texture mostra l'immagine specchiata da dietro) e il braccio che saluta resta visibile. In `scene_builder.py` la `overview` è tornata com'era.
- **Le ombre costano molto più da lontano.** Rendering 640x480, mediana di 15: camera sulla testa 85 ms con ombre e riflessi, 66 ms senza riflessi, **29 ms senza ombre**; camera esterna **342 ms** con tutto, 253 ms senza riflessi, **82 ms senza ombre né riflessi**. A 480x360 la camera esterna non è più veloce (463 ms con tutto): il costo dipende dalla scena e dalle ombre, non dai pixel.
- **Non fare un secondo rendering dentro lo stesso ciclo della camera del robot:** il simulatore pubblicava solo 2,3 immagini al secondo invece di 9,5, perché ogni giro durava circa 440 ms. Con un **thread dedicato**, con ombre e riflessi spenti, la vista esterna è arrivata a circa 8,6 immagini al secondo.
- **Registrare cambia l'esperimento:** con due rendering in concorrenza sulla CPU la camera del robot è scesa da circa 9,5 a circa **5,8 Hz** (render + JPEG 165 ms contro 88 ms). L'esito è rimasto lo stesso (1 saluto, primo rilevamento 8,84 s, braccio alzato 9,87 s), ma la GIF non mostra l'esperimento alla frequenza piena: le immagini annotate si aggiornano circa 5 volte al secondo.
- **GLFW non regge due `Renderer` creati o chiusi insieme in due thread:** il processo abortisce con `_glfwPlatformCreateMutex: Assertion mutex->posix.allocated == GLFW_FALSE`. Si risolve serializzando creazione e chiusura con un lucchetto. (Vale per qualsiasi progetto con più rendering in più thread.)
- **GIF e palette:** 128 colori davano bande evidenti sulla foto; 192 colori danno 5,7 MB e bande lievi.
- **La GIF contiene la foto di una persona vera** (ritaglio del `bus.jpg` di esempio di ultralytics, licenza d'uso non verificata): l'utente ha deciso di includerla nel repo (2026-12-04); `assets/` e `out*/`, con le foto originali, restano locali.

