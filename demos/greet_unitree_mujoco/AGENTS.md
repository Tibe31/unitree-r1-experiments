# AGENTS.md — progetto isolato «saluta la persona» (R1 sospeso + camera + YOLO, simulazione con DDS)

> **Per chi legge (un agente o un LLM che riparte da zero):** questo file è l'indice operativo di **questo progetto soltanto**. Non mescolarlo con il resto di
> `unitree-r1-experiments` (camminata dell'R1 con mjlab, policy, sim2sim): per quello c'è `../../AGENTS.md`. Cronaca, risultati ed errori: `docs/guida.md`.
> **Ultimo aggiornamento:** 2026-12-02.

## 1. Chi è l'utente e perché esiste il progetto
- Parla **italiano** e sta **imparando la physical AI**: «non devi mai dare nulla per scontato». Vuole capire ogni passo e avere **ordine**: per questo il progetto è isolato.
- Un cliente ha ordinato un **R1 EDU**; servono demo **concrete e verificabili in laboratorio**. Questo progetto è una di esse: il robot riconosce una persona e la saluta.
- Principio guida dell'utente: **simulare il più possibile ciò che accadrà con il robot vero**. Quindi **l'architettura DDS a processi separati è un requisito, non un dettaglio**:
  non riunire simulatore e controllore in un programma unico (l'utente l'ha escluso esplicitamente, e la demo a script unico è stata eliminata il 2026-12-02).

## 2. Regole di lavoro (preferenze dell'utente)
1. Spiega prima di agire quando lo chiede; definisci i termini. Risposte in italiano, strutturate, senza ripetere ciò che è già stato detto.
2. **Aggiorna `docs/guida.md` e questo file** appena impari qualcosa (esperimento, errore risolto, spiegazione), senza aspettare, e dillo nel messaggio finale.
3. **Distingui sempre verificato / non verificato**; se sbagli, correggiti apertamente (anche nella guida). Non presentare ipotesi come fatti.
4. **Codice commentato riga per riga** (richiesta esplicita sul codice nuovo): niente codice morto, nessuna variabile o import inutilizzato («stato dell'arte»).
5. **Commit solo su richiesta**; i **push li fa l'utente**. Messaggi di commit in italiano. Nessun token, password o email nei file.
6. Prima di cancellare o sovrascrivere guarda il bersaglio; backup per ciò che non è sotto git. Non rilanciare da soli processi fermati.
7. **Foto di persone vere** (`assets/`, `out*/`): solo uso locale, mai nel repo, mai mostrate al cliente. Unica eccezione deliberata dall'utente: la GIF in `docs/media/`.

## 3. Ambiente
- Windows 11 + WSL2 (Ubuntu, utente `andrea`). L'agente gira su Windows e raggiunge WSL con `wsl.exe -d Ubuntu -- bash -s <<'EOF' ... EOF` (heredoc **con apici**; i testi lunghi con Write su file e poi `python3 script.py`: gli apici inversi dentro un heredoc senza apici vengono eseguiti dalla shell).
- File Linux con **LF** (verifica: `tr -cd '\r' < file | wc -c` = 0). `uv` è in `~/.local/bin` (non nel PATH delle shell non interattive). Con Python in pipe/log usa `python -u`.
- **Un solo ambiente: `.venv/` dentro il progetto** (Python 3.11; `requirements.txt`; l'SDK di Unitree è installato editable dal clone `~/workspace/unitree_sdk2_python`). Tutti e tre i processi lo usano (`run_experiment.sh` lo cerca da solo). Creazione nel `README.md`. `uv pip install` con due indici richiede `--index-strategy unsafe-best-match`.
- RAM WSL 7,6 GB: non lanciare molte cose pesanti insieme. Display di WSLg (`DISPLAY=:0`) necessario anche per il rendering della camera senza finestra; `MUJOCO_GL=egl` fallisce.
- `cv2.imshow` **non parte** (plugin Qt di OpenCV senza `libSM`/`libICE`): la finestrina usa **pygame**.

## 4. Mappa dei file
| Cosa | Dove |
|---|---|
| Simulatore (processo 1) | `greet_sim.py` (riusa `config.py` e `UnitreeSdk2Bridge` di `~/workspace/unitree_mujoco/simulate_python`, **non modificati**) |
| Controllore (processo 2) | `greet_controller.py` (unico editore di `rt/lowcmd`) |
| Finestrina (processo 3) | `camera_viewer.py` (pygame; legge `rt/head_camera/annotated`) |
| Messaggio e argomenti camera | `camera_msg.py` (`CameraImage_`, `TOPIC_CAMERA`, `TOPIC_ANNOTATED`) |
| Mondo virtuale | `scene_builder.py` (`MjSpec` su `scene.xml` di Unitree, in memoria) |
| Saluto | `arm_wave.py` |
| Orchestrazione | `run_experiment.sh` (+ `summarize.py`); variabili `OUT_ROOT`, `VIEW=1|save` |
| GIF dimostrativa | `docs/media/persona_demo.gif` (montaggio di vista esterna + camera con YOLO; gli strumenti per produrla sono stati eliminati dopo l'uso). Contiene la foto di una persona vera (ritaglio del `bus.jpg` di esempio di ultralytics, licenza non verificata): **l'utente ha deciso di committarla il 2026-12-04**; `assets/` e `out*/` restano locali |
| Metadati della policy | `data/r1_policy_lungo1.onnx` (nomi giunti, posa, guadagni) |
| Risultati archiviati | `results/2026-12-02/` (solo JSON) |
| Ambiente | `.venv/` (locale), `requirements.txt` |
| Documentazione | `README.md`, `docs/guida.md` (parti 0-3), questo file |
| Locali (fuori repo) | `.venv/`, `assets/` (foto, ritaglio), `weights/` (YOLO), `out*/` |

**Chi chiama cosa:** nessun processo ne importa un altro; comunicano **solo via DDS** (dominio 1, interfaccia `lo`). Import interni: simulatore → `scene_builder`, `camera_msg`; controllore → `arm_wave`, `camera_msg`; finestrina → `camera_msg`. `run_experiment.sh` lancia i tre processi (simulatore, +3 s controllore, finestrina) e poi `summarize.py`.
Un argomento DDS nasce quando un programma lo dichiara (non c'è un server): vedi `docs/guida.md`, parte 0.

## 5. Stato verificato (simulazione)
- `./run_experiment.sh tutti` dopo il riordino: persona **1 saluto OK** (primo rilevamento 8,89 s, braccio alzato 9,75 s, conf. 0,95, immagine→comando 37 ms); vuota e oggetti **0 saluti OK**; manichino **FALLITO** (0 rilevamenti; nella prova precedente 2 su 260, conf. max 0,61: inaffidabile).
- Dopo l'unificazione dell'ambiente (2026-12-02): `./run_experiment.sh tutti` stessi esiti (persona OK 1 saluto, vuota/oggetti OK, manichino FALLITO) e `VIEW=1 ... --viewer` OK (finestrina x11, 109 immagini).
- Persona: 3 ripetizioni su 3 OK; con la finestra di MuJoCo (`--viewer`) OK, camera a circa 5 Hz invece di 9,5. Finestrina pygame aperta e verificata dal log (driver x11), lo schermo non è stato guardato dall'agente.
- Tempi: YOLO 38-46 ms su CPU, trasporto DDS locale 0,6-0,7 ms, render + JPEG 94-104 ms, simulatore all'81% del tempo reale (il saluto, temporizzato con l'orologio reale, dura 4,6 s reali ≈ 3,7 s simulati).

## 6. Non verificato / limiti
Nessuna prova sul robot reale; robot **sospeso rigidamente** (bacino fisso, non la band elastica di `unitree_mujoco`); saluto **in anello aperto**, **non** provato con la policy di camminata (comanda anche le braccia); persona = cartello piatto con foto; posizione della camera **stimata** (0,095; 0; 0,37 m nel sistema del busto), FOV 75° contro i 124° dichiarati dai venditori; argomenti e formato della camera vera **ignoti**; un solo modello YOLO, poche ripetizioni, nessuna variazione di luce/sfondo/persone; licenza YOLO (ultralytics AGPL-3.0) e dei dati con persone **non verificate** per uso commerciale.

## 7. Errori già incontrati (non ripeterli)
| Sintomo | Causa | Soluzione |
|---|---|---|
| Immagine bianca dalla camera | camera dentro la mesh della testa | spostata a x = 0,095 m davanti |
| `render cannot be called after close` | `Renderer.close()` prima dell'ultima immagine | chiudere solo a fine ciclo |
| Persona non riconosciuta da YOLO | rilevatore addestrato su foto, il manichino è troppo semplice | cartello con foto; il manichino resta come caso negativo |
| Trasparenza della texture ignorata | MuJoCo non usa l'alfa | sfondo grigio uniforme |
| Falso successo (manichino «OK» senza saluto) | l'atteso era «nessun saluto» | atteso = 1 saluto per persona e manichino |
| `UnboundLocalError: mujoco` | `import mujoco.viewer` dentro `main()` | `import mujoco.viewer as mjv` |
| `Could not load the Qt platform plugin "xcb"` | mancano `libSM`/`libICE` | finestra con pygame |
| `uv: command not found` | non nel PATH non interattivo | `export PATH=$HOME/.local/bin:$PATH` |
| `uv pip install`: `no version of certifi==...` | con `--extra-index-url` uv guarda solo il primo indice che ha il pacchetto | `--index-strategy unsafe-best-match` |
| Più saluti contati per uno | il polso oscilla attorno alla soglia | isteresi ±5 cm |

## 8. Prossimi passi possibili (nessuno iniziato)
1. Saluto con la **policy di camminata attiva** (robot non sospeso): sovrascrivere le azioni delle braccia o riaddestrare; misurare l'inclinazione del busto.
2. Riprodurre i difetti reali: ritardo e jitter dell'immagine, perdita di messaggi, frequenza più bassa.
3. Camera vera: chiarire con Unitree argomento, formato e accesso; poi sostituire `rt/head_camera/jpeg`. Per il robot reale: dominio `0` e nome dell'interfaccia di rete (guida principale, sezione 30).
4. Più persone, luci, abbigliamenti; una foto di persona **con consenso** per le prove con il cliente.
