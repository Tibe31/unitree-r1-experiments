# «Saluta la persona»: un robot R1 sospeso riconosce una persona con la camera e la saluta (simulazione con DDS)

Progetto **isolato** per studiare la physical AI con un esempio concreto: un robot umanoide Unitree R1, tenuto sospeso, guarda con una camera simulata sulla testa; quando YOLO riconosce una persona davanti a sé, alza il braccio destro e saluta.
La parte importante non è il saluto ma **l'architettura**: simulatore e controllore sono **processi separati che parlano solo via DDS**, come farebbero un controllore e il robot vero. Non c'è un programma unico.

> Stato: **solo simulazione**, nessuna prova sul robot reale. Per chi riparte da zero: leggi `AGENTS.md`; per la cronaca completa, i risultati e i limiti: `docs/guida.md`.

## Come appare (GIF)
![Esperimento in esecuzione: a sinistra la vista esterna, a destra la camera del robot con i riquadri di YOLO](docs/media/persona_demo.gif)

A sinistra la vista esterna (il robot sospeso e la persona che entra dal bordo destro), a destra quello che vede il robot con i riquadri di YOLO (arancione = persona scartata dal filtro, verde = persona valida) e lo stato del controllore. È un montaggio di due viste della stessa esecuzione, non una registrazione dello schermo.

## Come sono fatti i tre processi
```
 greet_sim.py                                   greet_controller.py                         camera_viewer.py
 MuJoCo + bridge di Unitree (non modificato)    "il cervello"                               "gli occhi dell'osservatore"
 robot sospeso, persona che cammina,            ┌─ muscoli: 200 Hz, tutti i giunti ┐         finestra con quello che
 camera sulla testa (10 Hz)                     └─ occhi: JPEG → YOLO → "saluta?"  ┘         vede il robot + riquadri di YOLO
       │  rt/lowstate (stato dei giunti)  ───────────►  │
       │  ◄──────────────  rt/lowcmd (comandi ai motori)│
       │  rt/head_camera/jpeg (foto, argomento NOSTRO) ►│
       │                                                │  rt/head_camera/annotated (NOSTRO) ──────────►
```
Argomenti `rt/lowstate` e `rt/lowcmd`: quelli di Unitree. I due `rt/head_camera/...` li abbiamo inventati noi: **la camera vera potrebbe avere argomento e formato diversi** (da chiarire con Unitree).

## Cosa contiene la cartella
| File | Cosa fa |
|---|---|
| `greet_sim.py` | Simulatore: riusa `config.py` e `UnitreeSdk2Bridge` di `~/workspace/unitree_mujoco` (**non modificati**) con la scena di `scene_builder.py`; pubblica le immagini; muove la persona; scrive `sim_log.json` |
| `greet_controller.py` | Controllore: **unico** editore di `rt/lowcmd`; thread di controllo a 200 Hz e thread di percezione (YOLO + macchina a stati); scrive `controller_log.json` |
| `camera_viewer.py` | Finestrina (pygame) che mostra le immagini annotate dal controllore: riquadro verde = persona valida, arancione = scartata, stato del robot, ritardo. Solo osservatore |
| `camera_msg.py` | Il messaggio DDS `CameraImage_` (tempo simulato, orologio reale, dimensioni, JPEG) e i nomi dei due argomenti |
| `scene_builder.py` | Costruisce il mondo con `MjSpec` partendo da `scene.xml` di Unitree: robot sospeso, camera `head_cam`, persona (foto, manichino, oggetti-esca) |
| `arm_wave.py` | Solo la traiettoria del saluto (matematica, senza MuJoCo né DDS) |
| `make_cutout.py` | Strumento una tantum: ritaglia una persona da una foto (`assets/person_cutout.png`) con `yolo11n-seg` |
| `run_experiment.sh` | Lancia i processi per uno o più scenari e stampa la tabella; `summarize.py` unisce i log |
| `data/r1_policy_lungo1.onnx` | Copia dell'ONNX della policy (run `lungo1`): se ne usano solo i **metadati** (nomi dei giunti, posa di default, guadagni) |
| `requirements.txt` | Versioni esatte dei pacchetti dell'ambiente (l'SDK di Unitree si installa a parte, vedi sotto) |
| `results/` | Log JSON delle prove (senza immagini) |
| `docs/guida.md` | Guida del progetto: DDS in breve, glossario, parti 1-3 con risultati, limiti ed errori |
| `.venv/`, `assets/`, `weights/`, `out*/` | Locali, **non nel repo**: ambiente Python, foto di prova (persone vere), pesi YOLO, risultati con immagini |

## Prerequisiti
- Clone di `unitree_mujoco` in `~/workspace/unitree_mujoco` (scena `unitree_robots/r1/scene.xml`, `simulate_python/config.py` e bridge, letti senza modifiche).
- **Un solo ambiente Python**, dentro il progetto (`.venv/`, non nel repo), usato da simulatore, controllore e finestrina. Versioni esatte in `requirements.txt` (mujoco 3.16.0, torch 2.15.0 CPU, ultralytics 8.4.225, onnxruntime, opencv headless, pygame, cyclonedds 0.10.2). Creazione (verificata il 2026-12-02):
  ```bash
  cd ~/unitree-r1-experiments/demos/greet_unitree_mujoco
  export PATH=$HOME/.local/bin:$PATH        # uv non e' nel PATH delle shell non interattive
  uv venv --python 3.11 .venv
  uv pip install --python .venv/bin/python --index-strategy unsafe-best-match -r requirements.txt   # (indice PyTorch CPU + PyPI)
  uv pip install --python .venv/bin/python --no-deps -e ~/workspace/unitree_sdk2_python             # SDK di Unitree (clone esterno, editable)
  ```
- `weights/yolo11n.pt` (e `yolo11n-seg.pt` per `make_cutout.py`) e `assets/person_cutout.png` (prodotto da `make_cutout.py`): non sono nel repo.
- Rendering della camera in WSL: solo il backend OpenGL predefinito di MuJoCo, che usa il display di WSLg (`DISPLAY=:0`); `MUJOCO_GL=egl` **non funziona**.

## Come si lancia
```bash
cd ~/unitree-r1-experiments/demos/greet_unitree_mujoco
./run_experiment.sh tutti                                   # persona, manichino, vuota, oggetti (circa 35 s reali ciascuno) + tabella
VIEW=1 ./run_experiment.sh persona --viewer --duration 40   # con la finestra di MuJoCo e la finestrina della camera
VIEW=save ./run_experiment.sh persona                       # niente finestre: salva fotogrammi in out/persona/viewer/
./run_experiment.sh persona --distance 3.0                  # le opzioni dopo lo scenario vanno al simulatore
OUT_ROOT=out_prova ./run_experiment.sh persona              # cartella dei risultati diversa (default: out/)
```
Il simulatore aspetta il primo `LowCmd` (fino a 90 s); la persona parte 6 s di simulazione dopo; il controllore termina da solo quando le immagini finiscono.
Prima di rilanciare controlla che non restino processi: `pgrep -fa "greet_(sim|controller)|camera_viewer"` non deve restituire nulla.

## Risultati (simulazione, `./run_experiment.sh tutti`)
| Scenario | Atteso | Esito |
|---|---|---|
| persona (foto ritagliata) | 1 saluto | **OK** (3 ripetizioni su 3 + prove con finestra) |
| scena vuota | nessuno | OK |
| oggetti-esca (appendiabiti, sedia, pianta) | nessuno | OK |
| manichino di forme semplici | 1 saluto | **FALLITO**: YOLO, addestrato su foto, lo riconosce a tratti o per nulla |

Tempi misurati (portatile, CPU): immagine → comando di saluto 35-56 ms; YOLO 38-46 ms; simulatore a circa l'81% del tempo reale. Non rappresentativi del robot reale. Tutti i dettagli: `docs/guida.md`.

## Limiti (da non dimenticare)
Robot **sospeso rigidamente** (bacino fisso), non con la band elastica; saluto **in anello aperto**, senza la policy di camminata; persona = **cartello piatto** con una foto; posizione della camera **stimata**; argomenti della camera **nostri**; nessuna prova sul robot reale né con ritardi di rete reali.
Le immagini in `assets/` e `out*/` ritraggono persone vere: **uso solo locale**, non vanno nel repo né mostrate al cliente.
La GIF `docs/media/persona_demo.gif` è l'**unica eccezione**: contiene la stessa foto (una persona del `bus.jpg` di esempio di ultralytics, licenza d'uso non verificata) e l'utente ha deciso di includerla nel repo (2026-12-04).
