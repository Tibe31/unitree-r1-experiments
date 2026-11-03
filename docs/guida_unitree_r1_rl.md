# Far camminare l'Unitree R1 in simulazione: cronaca completa della sessione

Questo documento riporta, in ordine, tutto ciò che è stato detto e fatto a partire dalla richiesta
*"ok, ora vorrei capire come fare a far camminare unitree-r1"*, compresi i comandi eseguiti, gli errori
incontrati, le correzioni e i risultati. L'obiettivo dell'utente è **imparare**: le spiegazioni
non danno nulla per scontato.

Data della sessione: 2026-10-27. Macchina: Windows 11 + WSL2 (Ubuntu), GPU NVIDIA RTX 5060 Laptop.

Convenzioni usate in questo file:
- **[verificato]** = letto nei file/repo o misurato con un comando durante la sessione.
- **[conoscenza generale]** = affermazione non verificata in questa sessione (può essere imprecisa).
- I comandi WSL sono stati lanciati da Claude Code (Windows) come `wsl.exe -d Ubuntu -- bash -lc '...'`.
  In un terminale Ubuntu normale basta il contenuto tra apici.

---

## 0. Contesto precedente (breve)

- Esiste un repository privato su GitHub, `unitree-r1-experiments` (utente `Tibe31`), in `~/unitree-r1-experiments`.
  Contiene **solo i file modificati o aggiunti** rispetto a due repository ufficiali Unitree:
  `unitree_mujoco` e `unitree_sdk2_python` (cloni in `~/workspace`).
- `sync.sh` copia nel repo i file cambiati nei cloni (rileva i file con `git`, non ha un elenco fisso).
  Flusso: `cd ~/unitree-r1-experiments && ./sync.sh -n` (anteprima), `./sync.sh`, `git status`, `git add -A && git commit -m "..." && git push`.
- Commit nel repo, in ordine: `8b7792b` (primo), `d071305` (sync.sh), `48f3a92` ("add right elbow movement").
  `d071305` e `48f3a92` risultavano non ancora pushati; il push richiede un Personal Access Token GitHub
  (la password dell'account non è accettata da Git): `! cd ~/unitree-r1-experiments && git push`.
- Quando l'utente ha scritto "committa", `git status` nel repo era pulito: non c'era nulla da committare.
- Esempi a basso livello già presenti nel repo: `r1_low_level_example.py`, `r1_arm_example.py`, `r1_leg_example.py`
  (in `unitree_sdk2_python/example/r1/low_level/`), da lanciare con `unitree_mujoco/simulate_python/unitree_mujoco.py`
  (dominio DDS `1`, interfaccia `lo`).

---

## 1. Prima risposta: come far camminare l'R1 (due strade)

### Strada 1: robot reale, controllo ad alto livello
Il robot ha un controller di locomozione interno. L'SDK lo espone con `LocoClient`
(`unitree_sdk2py/r1/loco/r1_loco_client.py`), con un esempio in
`unitree_sdk2_python/example/r1/high_level/r1_loco_client_example.py`:

```bash
python r1_loco_client_example.py <interfaccia_di_rete>
```

Sequenza dell'esempio: `damp` -> `stance` -> `start` (attiva la locomozione; l'esempio avverte di farlo
**con il robot sospeso**) -> `move forward` / `move lateral` / `move rotate`. Altre opzioni nell'esempio:
`zero torque`, `wave hand1/2`, `shake hand`, `Lie2StandUp`, `StandUp2Lie`.
**[verificato]** il contenuto dell'esempio. **[non verificato]** l'affermazione fatta in sessione che nel
simulatore `unitree_mujoco` non ci sia il controller interno, quindi il `LocoClient` in simulazione non avrebbe
chi risponde.

### Strada 2: simulazione, serve una policy di camminata
In MuJoCo c'è solo il controllo a basso livello (coppie/posizioni dei giunti, come nei `r1_leg_example.py`).
Per camminare serve una **policy**:
- **Reinforcement learning (RL)**: si addestra una rete neurale in simulazione, poi la si esegue (sim-to-sim, poi sim-to-real).
- **Controllo classico**: generatore di andatura + cinematica inversa; più laborioso e fragile per un umanoide.

L'utente ha scelto: **restare in simulazione**, cercare una policy pre-addestrata.

Comandi di esplorazione usati:
```bash
cd ~/unitree-r1-experiments && ls -R . ; cat README.md | head -60
ls ~/workspace
grep -ril "r1" ~/workspace/unitree_sdk2_python/example
cd ~/workspace/unitree_sdk2_python; cat example/r1/high_level/r1_loco_client_example.py | head -80
ls unitree_sdk2py/r1/ unitree_sdk2py/r1/loco
ls ~/workspace/unitree_mujoco/unitree_robots/r1      # R1_C++.xml, meshes, scene.xml
```

---

## 2. Ricerca di una policy pre-addestrata

Ricerca web + lettura delle pagine GitHub. Risultati:

- **unitree_rl_gym** (<https://github.com/unitreerobotics/unitree_rl_gym>) **[verificato da pagina]**:
  supporta Go2, H1, H1_2, G1 (**non l'R1**). Ha policy pre-addestrate in `deploy/pre_train/{robot}/motion.pt`
  e lo script `deploy/deploy_mujoco/deploy_mujoco.py` (config in `deploy/deploy_mujoco/configs/`, es. `g1.yaml`).
- **unitree_rl_mjlab** (<https://github.com/unitreerobotics/unitree_rl_mjlab>) **[verificato da pagina]**:
  supporta Go2, A2, As2, G1, R1, H1_2, H2. Ha il task di velocità `Unitree-R1-Flat`. **Nessuna policy pre-addestrata
  dichiarata**: si addestra. Esporta in ONNX (`policy.onnx`, `policy.onnx.data`).
- Altri progetti (RoboVerse, VinRobotics) trovati dalla ricerca: nessuna evidenza di una policy R1 pronta.

**Conclusione: non esiste una policy pre-addestrata per l'R1 reperita; va addestrata con unitree_rl_mjlab.**

Sources:
- <https://github.com/unitreerobotics/unitree_rl_mjlab>
- <https://github.com/unitreerobotics/unitree_rl_gym>

---

## 3. Cosa sono unitree_rl_gym e unitree_rl_mjlab, e le differenze

Entrambi sono progetti Unitree per **addestrare con RL una policy di locomozione** e portarla in MuJoCo o sul robot reale.
Cambia il simulatore usato per l'addestramento.

| | unitree_rl_gym | unitree_rl_mjlab |
|---|---|---|
| Simulatore di training | Isaac Gym (NVIDIA, **abbandonato**) [conoscenza generale] | MuJoCo su GPU (mjlab + mujoco-warp) |
| Manutenzione | ferma [conoscenza generale: legata a Isaac Gym Preview, sostituito da Isaac Lab] | attiva (ultimo commit clonato: 2026-04-13) |
| R1 | no | sì |
| Policy pre-addestrate | sì (G1, H1, ...) | non dichiarate (nel repo solo due `.onnx`, entrambi G1) |
| Distanza dal setup MuJoCo dell'utente | training e test in motori diversi | training e test entrambi MuJoCo |

- Isaac Gym Preview [conoscenza generale]: funziona solo con Python 3.8 e vecchie versioni di PyTorch, Linux e GPU NVIDIA;
  NVIDIA lo ha sostituito con Isaac Lab. È il motivo per cui `unitree_rl_gym` ha pochi commit recenti.
- mjlab porta l'API di Isaac Lab (task, ambienti, ricompense) su MuJoCo con simulazione GPU.

**Scelta per l'R1: unitree_rl_mjlab.**

---

## 4. Verifica della macchina (GPU, RAM, Python)

Comando:
```bash
nvidia-smi
ls /usr/lib/wsl/lib | head          # libcuda presente = GPU visibile in WSL
nproc ; free -h | head -2 ; df -h ~ | tail -1
python3 --version ; uname -r
```

Risultati **[verificati]**:

| | Valore |
|---|---|
| GPU | NVIDIA GeForce RTX 5060 Laptop, 8 GB VRAM, driver 592.00 (Windows) / 590.62 (WSL), CUDA 13.1 |
| GPU in WSL | visibile (`nvidia-smi` funziona, `libcuda` presente) |
| CPU | 16 core |
| RAM in WSL | 7,6 GB (poca) |
| Disco | 953 GB liberi |
| Python di sistema in WSL | 3.14.4 (troppo nuovo per le librerie, vedi sotto) |

Note:
- Una GPU da 8 GB basta per questo addestramento, con meno ambienti paralleli di un server.
- **RAM**: WSL ne ha 7,6 GB. Si può alzare in `C:\Users\Andrea\.wslconfig` (es. `memory=16GB`, poi `wsl --shutdown`).
  L'utente ha detto che il PC ha "committed 23.5/47.6 GB" e ha scelto di **provare senza espandere WSL**
  (nei fatti ha funzionato, vedi sezione 9).
  **CORREZIONE [verificata in seguito]**: "committed 47.6 GB" nel Task Manager include il file di paging su disco,
  non è la RAM fisica. La RAM fisica del PC è **15,6 GB** (misurata con `Win32_OperatingSystem`, ~3 GB liberi a un certo punto).
  Quindi non conviene alzare molto il limite di WSL: toglierebbe memoria a Windows. L'addestramento (2048 ambienti)
  usa ~3,4 GB in WSL, quindi il limite attuale basta. Una finestra `play.py` aperta costa ~3,5 GB: farne girare una
  sola alla volta; una `play.py` rimasta aperta 51 minuti ha causato l'interruzione automatica di un comando in background
  per memoria bassa.
- GPU Blackwell (serie 50): serve PyTorch costruito per CUDA 12.8 o successivi. Si verifica solo provando.

---

## 5. Clonazione di unitree_rl_mjlab e requisiti

Comandi:
```bash
cd ~/workspace && git clone --depth 1 https://github.com/unitreerobotics/unitree_rl_mjlab.git
cd unitree_rl_mjlab
git log -1 --format="%h %ad %s" --date=short       # 1425b15 2026-04-13 "Fix the warnings during rough-terrain training."
find deploy/robots/r1 -type f
find . -name "*.onnx*" -o -name "*.pt"
cat setup.py
sed -n 1,80p README.md
cat doc/setup_en.md | head -60
```

Fatti **[verificati]**:
- `deploy/robots/r1/` contiene solo codice C++ e configurazioni (`main.cpp`, `config.yaml`, `deploy.yaml`, ...), **nessun `.onnx`**.
  Gli unici `.onnx` del repo sono del G1: `g1/.../velocity/v0/exported/policy.onnx` e una danza `mimic/dance1_subject2`.
  Quindi **per l'R1 la policy va addestrata**.
- `setup.py` richiede `mjlab==1.2.0` e `mujoco-warp==3.5.0`.
- Requisiti di `mjlab 1.2.0` da PyPI: Python `>=3.10,<3.14`, `torch>=2.7`, `warp-lang>=1.12`, `mujoco-warp>=3.5.0`,
  `mujoco>=3.5.0`, `rsl-rl-lib==5.0.1`, `tensordict`, `onnxscript`, `wandb`, `tensorboard`, ecc.
- La guida ufficiale (`doc/setup_en.md`) consiglia Ubuntu 22.04, driver NVIDIA >= 550, ambiente conda Python 3.11.
- Il README elenca i task di velocità: `Unitree-Go2-Flat`, `Unitree-G1-Flat`, `Unitree-G1-23Dof-Flat`,
  `Unitree-H1_2-Flat`, `Unitree-A2-Flat`, `Unitree-R1-Flat`.

---

## 6. Che cos'è `Unitree-R1-Flat` (spiegazione)

È l'identificativo di un **task** registrato in `src/tasks/velocity/config/r1/__init__.py`
(con `register_mjlab_task`). Si legge:
- **Unitree-R1**: il robot.
- **Flat**: terreno piano liscio. Esiste anche `Unitree-R1-Rough` (terreno irregolare, più difficile).
- Il tipo di task (cartella `velocity`) è **inseguimento di velocità**: la policy deve far muovere il robot
  alla velocità richiesta.

### Cos'è un task di reinforcement learning
L'RL addestra un controllore **per tentativi**, senza dire come camminare. Servono tre ingredienti, e il task li definisce:

1. **Ambiente**: simulazione del robot su un piano (`env_cfgs.py`): sensori di contatto dei piedi, sensore di
   auto-collisione, spinte casuali (`push_robot`) per la robustezza.
2. **Osservazioni e azioni**: la policy è una rete neurale (`rl_cfg.py`: strati nascosti 512-256-128, attivazione ELU).
   - *Input*: ciò che il robot "sente" (orientamento, velocità e posizioni dei giunti, comando di velocità).
   - *Output*: le **posizioni target dei giunti** (`JointPositionActionCfg`) moltiplicate per `R1_ACTION_SCALE`;
     poi i controllori dei motori simulati cercano di raggiungerle. Stesso principio dei `r1_leg_example.py`,
     ma qui i valori li decide la rete.
3. **Ricompensa (reward)**: punteggio a ogni istante; il robot impara a ripetere ciò che lo fa salire.
   Ricompense viste in `env_cfgs.py`: `pose` (postura naturale; `std_standing`, `std_walking`, `std_running`
   dicono quanto ogni giunto può scostarsi: anche e caviglie strette per l'equilibrio, ginocchia e `hip_pitch`
   larghe a 0,5), `body_orientation_l2` e `body_ang_vel` (busto `torso_link` inclinato/rotante),
   `foot_clearance`, `foot_slip`, `self_collisions` (peso -1).
   Il log di addestramento ne mostra altre: `track_linear_velocity`, `track_angular_velocity`, `foot_gait`,
   `stand_still`, `soft_landing`, `joint_acc_l2`, `joint_pos_limits`, `action_rate_l2`, `angular_momentum`,
   `is_terminated`. Pesi stampati da `play.py` (parziali): `body_orientation_l2` -1.0, `pose` 1.0, `body_ang_vel` -0.05,
   `angular_momentum` -0.025, `is_terminated` -200.0, `joint_pos_limits` -10.0, `action_rate_l2` -0.05,
   `foot_gait` 0.5, `foot_clearance` -1.0, `foot_slip` -0.25, `soft_landing` -0.001, `stand_still` -1.0,
   `self_collisions` -1.0.

### L'addestramento (PPO)
Algoritmo **PPO** (Proximal Policy Optimization), parametri in `rl_cfg.py`:
- migliaia di robot simulati **in parallelo** sulla GPU (`--env.scene.num-envs=N`);
- ogni robot fa 24 passi (`num_steps_per_env=24`), poi si aggiorna la rete;
- fino a 10001 iterazioni (`max_iterations`), checkpoint ogni 100 (`save_interval`);
- `learning_rate=1e-3` adattivo, `gamma=0.99`, `lam=0.95`, `clip_param=0.2`, `entropy_coef=0.01`.

**Actor e critic**: due reti. L'*actor* è la policy che sceglie le azioni. Il *critic* serve solo in addestramento:
stima quanto vale la situazione e stabilizza l'apprendimento; può vedere informazioni extra (es. `foot_height`)
che il robot reale non avrebbe, e viene **scartato** nell'esportazione.
Dal log: actor 83 input -> 24 output (24 giunti), critic 98 input -> 1.

### Risultato finale dell'addestramento
Un file `policy.onnx` (l'actor), leggibile da programmi esterni; `scripts/play.py` lo visualizza.

Limite segnalato: la configurazione R1 sembra adattata dal G1 (commenti su "arm swing", nomi giunti `waist_*`, `wrist`).
Se la camminata viene male, il primo posto dove guardare è la configurazione del task.

---

## 7. Installazione dell'ambiente (con tutti i problemi incontrati)

### 7.1 Creazione ambiente e installazione
```bash
cd ~/workspace/unitree_rl_mjlab
uv venv --python 3.11 .venv
source .venv/bin/activate
uv pip install torch --index-url https://download.pytorch.org/whl/cu128
uv pip install -e .
```
Esito: installato. Nota **[verificata]**: nonostante l'indice `cu128`, il pip ha installato `torch 2.14.1+cu130` (CUDA 13.0).

### 7.2 Verifica PyTorch/GPU
```bash
python - <<EOF
import torch, warp as wp
print("torch", torch.__version__, "cuda", torch.version.cuda, "avail", torch.cuda.is_available())
print(torch.cuda.get_device_name(0), torch.cuda.get_device_capability(0))
x=torch.randn(1000,1000,device="cuda"); print("matmul ok", (x@x).sum().item()!=0)
wp.init(); print("warp", wp.__version__, wp.get_cuda_devices())
import mjlab, mujoco_warp; print("mjlab ok")
EOF
```
Risultato: PyTorch vede la RTX 5060 (capability 12,0 = Blackwell), il prodotto di matrici su GPU funziona,
Warp 1.18.0 vede `cuda:0`. **Ma `import mujoco_warp` fallisce.**

### 7.3 Problema 1: `mujoco` troppo recente
Errore: `AttributeError: type object 'mujoco._enums.mjtEnableBit' has no attribute 'mjENBL_MULTICCD'`.
Causa **[verificata]**: il gestore pacchetti ha installato `mujoco 3.17.0` (i requisiti dicono solo `>=3.5.0`, senza limite superiore),
che ha rimosso un'opzione ancora usata da `mujoco-warp 3.5.0`.
```bash
uv pip list | grep -i -E "^(mujoco|mjlab|warp|torch|rsl)"
uv pip install "mujoco==3.5.0"
```

### 7.4 Problema 2: manca `scipy`
Errore: `ModuleNotFoundError: No module named 'scipy'` (`mjlab` lo importa in `terrains/heightfield_terrains.py` senza dichiararlo).
```bash
uv pip install scipy
python scripts/list_envs.py        # mostra i task; Unitree-R1-Flat (n. 28) e Unitree-R1-Rough (n. 29) presenti
```

### 7.5 Problema 3: `warp-lang` troppo recente
Errore al primo avvio di `train.py`: `AttributeError: module 'warp' has no attribute 'context'` (in `mjlab/sim/sim.py`, `_should_use_cuda_graph`).
Causa: `warp-lang 1.18.0` più nuovo di quanto `mjlab 1.2.0` si aspetti.
```bash
uv pip install "warp-lang==1.12.0"      # il minimo richiesto da mjlab
```

### 7.6 Problema 4: logger Weights & Biases incompatibile
Errore: `pydantic_core._pydantic_core.ValidationError: ... start_method ... Extra inputs are not permitted`
(il pacchetto `wandb` installato è troppo nuovo per `rsl-rl`). Soluzione: usare TensorBoard (locale, senza account):
`--agent.logger=tensorboard` (opzioni: `wandb`, `tensorboard`; default `wandb`).

### Riepilogo correzioni nel `.venv` del progetto
`mujoco==3.5.0`, `scipy` aggiunto, `warp-lang==1.12.0`, logger `tensorboard`.

---

## 8. Test di fumo (3 iterazioni, 256 ambienti)

```bash
python scripts/train.py Unitree-R1-Flat --env.scene.num-envs=256 --agent.max-iterations=3 --agent.logger=tensorboard
```
Risultati **[verificati]**: parte, ~4900 passi/s, 1,25 s/iterazione (con 256 ambienti la GPU è poco sfruttata).
Dopo 3 iterazioni le metriche non significano nulla (`fell_over` 7,7, episodi di ~60 passi, `Mean action std` 1,00:
rete ancora casuale).

---

## 9. Corsa breve: 300 iterazioni, 2048 ambienti

Decisione concordata con l'utente (corsa breve prima di quella lunga; senza espandere la RAM di WSL).

```bash
cd ~/workspace/unitree_rl_mjlab && source .venv/bin/activate
nohup python scripts/train.py Unitree-R1-Flat --env.scene.num-envs=2048 \
  --agent.max-iterations=300 --agent.logger=tensorboard > ~/train_r1_short.log 2>&1 &
nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv
free -h
grep -E "Learning iteration|Steps per second|Mean reward|Mean episode length" ~/train_r1_short.log | tail -4
```

Risorse misurate a 90 s (iterazione 30): GPU ~1022 MiB su 8151, utilizzo 48%; RAM WSL 3,4 GiB usati su 7,6.
**La RAM di WSL non è stata un problema.** (Una misura `nvidia-smi` dopo la fine del processo dà 23 MiB: non è il consumo reale.)

Risultato finale **[verificato]**: 300 iterazioni in 8 min 43 s, 14.745.600 passi totali, ~25.800 passi/s.

| | iterazione 0 | iterazione 299 |
|---|---|---|
| Durata media degli episodi | ~60 passi | **513 passi** |
| Ricompensa media | -8,3 | -3,1 |
| Deviazione standard delle azioni | 1,00 | 0,62 |

Altri valori alla fine: `track_linear_velocity` 0,008 -> 0,18; `foot_gait` 0,015 -> 0,15;
`Metrics/twist/error_vel_xy` 0,74; `error_vel_yaw` 1,71; `Episode_Termination/time_out` 0,75; `fell_over` 3,17.

Interpretazione: il robot cade molto meno (episodi molto più lunghi), ma segue ancora male la velocità richiesta.

File salvati in `~/workspace/unitree_rl_mjlab/logs/rsl_rl/r1_velocity/2026-10-27_17-12-21/`:
`model_0.pt`, `model_100.pt`, `model_200.pt`, `model_299.pt`, `params/`, `policy.onnx`
(questa è già una policy esportata, ma di una corsa troppo breve per camminare bene).
Esistono anche due cartelle di log dei test precedenti (`2026-10-27_15-34-26`, `2026-10-27_15-35-30`).

Stima per l'addestramento lungo: 10001 iterazioni ~ 4,8 ore (8,7 min per 300). Proposta: 3000 iterazioni (~1 h 25 min),
con possibilità di guardare i checkpoint intermedi con `play.py` mentre l'addestramento prosegue.

---

## 10. Visualizzazione con `play.py` e la domanda su MuJoCo

L'utente ha chiesto se non si potesse usare MuJoCo (cioè se MuJoCo non fosse ancora stato "toccato").

Chiarimento:
- **MuJoCo è già stato usato** senza finestra: mjlab usa `mujoco-warp` (MuJoCo su GPU) come motore fisico;
  i 2048 robot dell'addestramento erano MuJoCo.
- **Non ancora toccato**: il `unitree_mujoco` dell'utente (finestra con bridge DDS e script esterni
  come `r1_leg_example.py`). Portare la policy lì è il passo **sim2sim**, che verifica che la camminata non dipenda
  dalle particolarità del simulatore di addestramento.

`play.py` ha l'opzione `--viewer {auto,native,viser}`: `native` = finestra ufficiale di MuJoCo; `viser` = nel browser;
`auto` sceglie `native` se c'è uno schermo, altrimenti `viser`. In WSL `DISPLAY=:0` e `WAYLAND_DISPLAY=wayland-0`
(WSLg attivo), quindi la finestra si apre sul desktop Windows.

```bash
python scripts/play.py Unitree-R1-Flat --help        # opzioni: --agent {zero,random,trained}, --checkpoint-file, --num-envs, --viewer, --video ...
python scripts/play.py Unitree-R1-Flat --agent trained \
  --checkpoint-file logs/rsl_rl/r1_velocity/2026-10-27_17-12-21/model_299.pt \
  --num-envs 1 --viewer native
```
Nota: il processo `play.py` è stato lanciato in background (`nohup`, log in `~/play_r1.log`) e può essere ancora in esecuzione;
va chiuso chiudendo la finestra o con `pkill -f play.py`.

### Cosa ha visto l'utente
**"Il robot è in piedi, fermo, non si muove e rimane fisso in piedi."**

Interpretazione data (coerente con i dati, ma non verificata direttamente):
- Il comando non era "stai fermo": in `src/tasks/velocity/velocity_env_cfg.py` il comando `twist` viene ripescato ogni 3-8 s
  (`resampling_time_range=(3.0, 8.0)`), con `lin_vel_x` in (-1, 2), `lin_vel_y` in (-1, 1), `ang_vel_z` in (-1, 1),
  e solo il 5% di ripescaggi è "fermo" (`rel_standing_envs=0.05`). In modalità `play` gli intervalli sono ridotti
  (`lin_vel_x` (-0,5, 1,0), `lin_vel_y` (-0,5, 0,5), `ang_vel_z` (-0,5, 0,5)).
- `error_vel_xy` = 0,74 a fine addestramento: era stato letto come "la policy non insegue il comando".
  **CORREZIONE**: è una lettura debole. Nel training lungo questa metrica vale 0,03 all'iterazione 0 (robot che cade subito),
  sale fino a ~1,14 e poi scende; da sola non misura la qualità della camminata. Gli indicatori più affidabili
  sono `track_linear_velocity` e `foot_gait` (vedi sezione 13).
- Plausibile spiegazione: cadere costa -200 (`is_terminated`), quindi all'inizio conviene restare immobili
  e incassare i premi di postura; camminare diventa conveniente solo più avanti. **[ipotesi]**
- Controllo suggerito: nella finestra MuJoCo il comando è disegnato come frecce vicino al robot (`debug_vis=True`).
  Se la freccia del comando punta in avanti ma il robot resta fermo, la policy ignora il comando.

Conclusione: dopo 300 iterazioni la policy ha imparato a **stare in piedi**, non ancora a **camminare**. È normale a questo stadio.

---

## 11. Domande concettuali dell'utente: task custom, RL vs imitation learning
*(Sezione basata su conoscenza generale, salvo dove indicato.)*

### Il task di camminata esisteva già?
Sì. Per l'R1 il repo ha solo `Unitree-R1-Flat` e `Unitree-R1-Rough` **[verificato da `list_envs.py`]**, scritti da Unitree.

### Se voglio un compito nuovo (es. prendere un oggetto) devo creare un task da zero?
Sì, un nuovo task va scritto. Un task = scena + osservazioni + ricompensa; cambiando l'obiettivo cambiano tutte e tre.

| Parte | Camminata (esiste) | Prendere un oggetto (da scrivere) |
|---|---|---|
| Scena | robot su un piano | robot, un tavolo, un oggetto in posizione casuale |
| Osservazioni | postura, velocità, comando di velocità | in più: posizione dell'oggetto e delle mani |
| Ricompensa | seguire la velocità, passo corretto, non cadere | avvicinare la mano, chiudere la presa, sollevare |

Non si parte da zero: `mjlab` fornisce i mattoni (gestori di ricompense, sensori, eventi) e si assemblano in un nuovo
file di configurazione come in `src/tasks/velocity/config/r1/`. Il lavoro difficile è **progettare la ricompensa**:
una ricompensa mal descritta porta a *reward hacking* (il robot massimizza il punteggio senza fare ciò che si voleva).

### Reinforcement learning vs imitation learning
Due modi di ottenere una policy; non sono alternative esclusive, nella pratica si combinano.

**RL** (quello usato qui)
- Dai: una funzione di ricompensa e un simulatore. Impara per tentativi (milioni), guidato dal punteggio.
- Pro: scopre soluzioni mai mostrate; robusto alle perturbazioni (adatto all'equilibrio).
- Contro: ricompensa difficile da scrivere; serve un simulatore veloce e fedele; movimenti a volte innaturali.

**Imitation learning (IL)**
- Dai: dimostrazioni (esperto, teleoperatore, video). Impara a imitarle, di solito con apprendimento supervisionato.
- Pro: niente ricompensa; movimenti naturali; funziona anche su robot reale senza simulatore.
- Contro: serve raccogliere dati; non sa fare molto oltre ciò che ha visto; gli errori si accumulano in situazioni nuove.

Regola pratica:
- Equilibrio e locomozione -> RL in simulazione.
- Manipolazione con compiti variabili (prendere, versare, piegare) -> spesso IL con dimostrazioni teleoperate,
  perché la fisica del contatto è difficile da simulare.
- Movimenti dall'aspetto umano (danza, gesti) -> ibrido.

### L'ibrido già presente nel repo: i task Tracking
`unitree_rl_mjlab` ha una seconda famiglia di task, **Tracking** (`Unitree-G1-Tracking`, `Unitree-G1-23Dof-Tracking`, ...;
il README parla di "Motion Imitation": file movimento `.csv` convertiti in `.npz` con `scripts/csv_to_npz.py`).
Qui la ricompensa premia l'**aderenza a un movimento di riferimento**: è RL con imitazione di movimento.
**[verificato]** esistono per il G1 (con una policy di danza già addestrata); per l'R1 non risultano.

### Applicato alla presa di un oggetto
- Con i mezzi del repo sarebbe un task RL nuovo.
- Due limiti: non è noto se il modello R1 usato abbia mani con dita comandabili (nei giunti letti compaiono `wrist`, non dita);
  l'RL di una presa richiede una simulazione fedele del contatto, difficile.
- Strada più alla portata: usare dimostrazioni prodotte con i propri script (es. `r1_arm_example.py`) come riferimento;
  è comunque un progetto grande.

### Consiglio dato
Finire il percorso attuale (far camminare l'R1 col task esistente): insegna l'intero ciclo
**task -> addestramento -> verifica -> sim2sim**, identico per qualsiasi task futuro (cambia solo il contenuto del task).
Poi, eventualmente, scegliere un secondo obiettivo piccolo (es. muovere un braccio verso un punto) per scrivere un task custom.
Domanda aperta all'utente: lo scopo finale è un lavoro solo in simulazione o un robot reale?

---

## 12. Stato attuale e prossimi passi (fotografia del momento: lo stato aggiornato è nella sezione 18)

Fatto:
- Ambiente Python 3.11 funzionante in `~/workspace/unitree_rl_mjlab/.venv` (con le 4 correzioni della sezione 7).
- Addestramento breve (300 iterazioni) completato; la policy sta in piedi ma non cammina.

Da fare (non ancora deciso/eseguito):
1. Chiudere `play.py` se ancora in esecuzione (`pkill -f play.py`).
2. Lanciare un addestramento più lungo (proposta: 3000 iterazioni, `--env.scene.num-envs=2048`, logger TensorBoard),
   controllando memoria GPU e RAM, e guardare i checkpoint intermedi con `play.py` (es. `model_1000.pt`).
   Possibile richiesta: "prima di procedere" l'utente voleva capire RL vs IL (sezione 11); la decisione sull'addestramento lungo è ancora aperta.
3. Dopo l'addestramento: sim2sim, cioè eseguire `policy.onnx` in `unitree_mujoco` (il simulatore con bridge DDS), non ancora fatto e
   non verificato che le istruzioni ufficiali coprano l'R1 (quelle trovate riguardano il G1).
4. Facoltativo: se serve più RAM per WSL, `.wslconfig` (non necessario finora).

Punti non verificati da tenere presenti:
- Se `unitree_mujoco` includa o no il controller di locomozione interno (affermato senza verifica).
- Il contenuto di `velocity_env_cfg.py` oltre ai comandi e ad alcune ricompense; il codice delle ricompense di inseguimento di velocità non è stato letto.
- Il consumo reale di memoria GPU ad alto numero di ambienti (misurato solo a 2048 ambienti: ~1 GB).

---

## 13. Training lungo: 3000 iterazioni (run `lungo1`)

Comando (lanciato da Claude Code, in background):
```bash
cd ~/workspace/unitree_rl_mjlab && source .venv/bin/activate
nohup python scripts/train.py Unitree-R1-Flat \
  --env.scene.num-envs=2048 \
  --agent.max-iterations=3000 \
  --agent.logger=tensorboard \
  --agent.run-name=lungo1 \
  > ~/train_r1_long.log 2>&1 &
```
- Log: `~/train_r1_long.log`. Checkpoint ogni 100 iterazioni in `logs/rsl_rl/r1_velocity/<data>_lungo1/`.
- Controllo: `grep "Mean episode length" ~/train_r1_long.log | tail -3`; fermare: `pkill -f scripts/train.py`.
- Opzioni di `train.py` verificate: `--video`, `--video-length`, `--video-interval` (registra un solo robot, `env.viewer.env_idx`);
  `--agent.resume`, `--agent.load-run`, `--agent.load-checkpoint` (riprendere da un checkpoint); `--gpu-ids`.
  **Non esiste una visualizzazione dal vivo durante il training**: alternative = video registrati (rendering in WSL non provato),
  `play.py` su un checkpoint (~3,5 GB di RAM), TensorBoard per le curve
  (`tensorboard --logdir ~/workspace/unitree_rl_mjlab/logs/rsl_rl/r1_velocity`, poi `http://localhost:6006`; non verificato da WSL).
- Risorse misurate: GPU ~1,1-1,3 GB su 8; RAM WSL ~3,3 GB su 7,6. ~25.800 passi/s.

Andamento misurato (grep sul log, ogni 300 iterazioni):

| Iterazione | Durata episodi | `track_linear_velocity` | `foot_gait` | `error_vel_xy` |
|---|---|---|---|---|
| 0 | 12 | 0,001 | 0,003 | 0,03 |
| 300 | 479 | 0,21 | 0,14 | 0,67 |
| 600 | 848 | 0,32 | 0,26 | 1,14 |
| 900 | 962 | 0,45 | 0,34 | 1,10 |
| 1200 | 977 | 0,57 | 0,38 | 0,81 |
| 1500 | 994 | 0,68 | 0,42 | 0,71 |
| 1622 | 992 | 0,68 | 0,42 | 0,70 |

Letture: a iterazione 1622 `fell_over` = 0, durata episodi ~1000 (sembra il massimo, non verificato),
`Mean reward` 30,0. `track_linear_velocity` e `foot_gait` crescono con regolarità: la camminata sta emergendo.
Non è ancora noto se il robot cammini in modo credibile: serve guardarlo con `play.py`.

Decisione dell'utente: **aspettare la fine del training, poi guardare `model_2999.pt` con `play.py`** (a training fermo,
per non rischiare problemi di memoria).

---

## 14. Risultato della verifica con `play.py` sul training lungo (`model_2999.pt`)

- Training `lungo1` finito: 3000 iterazioni in 1 h 51 min 52 s. Valori finali: `Mean reward` 37,4; durata episodi 995; `fell_over` 0;
  `track_linear_velocity` 0,75; `foot_gait` 0,44; `Mean action std` 0,37; `slip_velocity_mean` 0,098.
  Checkpoint ogni 100 iterazioni in `logs/rsl_rl/r1_velocity/2026-10-28_09-49-03_lungo1/` (`model_0.pt` ... `model_2999.pt`) + `policy.onnx` (845 KB).
- Comando di visualizzazione:
  ```bash
  python scripts/play.py Unitree-R1-Flat --agent trained \
    --checkpoint-file logs/rsl_rl/r1_velocity/2026-10-28_09-49-03_lungo1/model_2999.pt --num-envs 1 --viewer native
  ```
- **L'utente ha osservato: "il robot cammina".** (Prima, con la corsa breve da 300 iterazioni, il robot restava in piedi e fermo.)
- Lezione sul controllo dei processi: un ciclo `while pgrep -f "scripts/train.py"` lanciato con `bash -lc '...'` non termina mai, perché
  `pgrep -f` trova la riga di comando del ciclo stesso (contiene la stringa cercata). Il training era già finito; il segnale affidabile era
  il log (`Learning iteration 2999/3000`), la comparsa di `model_2999.pt` e la memoria GPU tornata bassa.
- Lezione sulla memoria: `play.py` occupa ~4 GB di RAM; lasciato aperto 51 minuti ha causato l'interruzione automatica di un comando
  in background (Claude Code lo ferma quando il sistema ha poca memoria). Va chiuso a fine uso (`pkill -f scripts/play.py`).

---

## 15. Pulizia del repo `unitree-r1-experiments` (terminazioni di riga e modifica non committata)

### 15.1 Falso allarme: CRLF
L'utente ha notato modifiche in `sync.sh` e `unitree_mujoco/simulate_python/unitree_mujoco.py`. Diagnosi **[verificata]**:
- `git diff` mostrava righe tolte e aggiunte in numero identico (171/171 e 208/208) e `sync.sh` passato da `100755` a `100644`.
- Ogni riga dei due file aveva un `CR` in più (67/67 e 104/104; nell'ultimo commit 0): le terminazioni erano passate da LF a CRLF.
  `git diff --ignore-cr-at-eol` non mostrava differenze di contenuto. Entrambi i file erano stati riscritti alle 09:30:51 del 27 ottobre,
  a 7 ms l'uno dall'altro; cosa li abbia riscritti **non è noto** (probabilmente un editor o uno strumento git lato Windows).
- Conseguenza: `sync.sh` con CRLF non funziona: `./sync.sh: line 10: set: pipefail: invalid option name` (exit 2).
- Il file originale Unitree `unitree_mujoco.py` usa CRLF (83 righe con CR), mentre la versione nel clone è LF: per questo `git diff` nel clone
  segnala tutto il file come modificato (187 righe) mentre le vere modifiche sono 25 righe.
- Comandi di diagnosi usati: `git status --short`, `git diff --stat`, `git diff --ignore-cr-at-eol`,
  `tr -cd '\r' < file | wc -c` (conta i CR), `git show HEAD:file | tr -cd '\r' | wc -c`, `stat -c "%a %n"`.
- Soluzione (con conferma dell'utente): `git checkout -- sync.sh unitree_mujoco/simulate_python/unitree_mujoco.py`, poi un file `.gitattributes`:
  ```
  # Terminazioni di riga: sempre LF (il repo si usa da WSL/Linux)
  *.sh text eol=lf
  *.py text eol=lf
  ```
  committato come `eb1f9a8`. Verificato: `sync.sh` torna `755`, 0 CR, e `./sync.sh -n` funziona.
  Limite: `.gitattributes` non impedisce a un editor Windows di riscrivere il file con CRLF; aiuta git a gestirlo.

### 15.2 Modifica vera: `r1_leg_example.py`
Poi git segnalava `unitree_sdk2_python/example/r1/low_level/r1_leg_example.py` (3 righe aggiunte, 1 tolta, **senza** CR):
aggiunta `LEFT_WRIST_ROLL_JOIN = 19` (refuso probabile per `JOINT`), commentata la riga del gomito destro e aggiunta quella che fa oscillare il polso sinistro.
La modifica era dell'utente (nel clone dal 23 ottobre, 20:34); la copia nel repo era stata aggiornata alle 13:12 del 28 ottobre da qualcosa che
aveva copiato il file dal clone (non da Claude, che aveva lanciato `sync.sh` solo con `-n`). Committata, con conferma, come `1eee956`.

Commit del repo, in ordine: `8b7792b`, `d071305`, `48f3a92`, `eb1f9a8`, `1eee956`. In quel momento gli ultimi quattro risultavano **non ancora pushati**;
in seguito sono stati pushati dall'utente (verificato in 17.8: `origin/main` era a `1eee956`).
Comando per pubblicare: `! cd ~/unitree-r1-experiments && git push` (Personal Access Token GitHub come password).

---

## 16. Sim2sim: lettura del codice di deploy (sola lettura, nessuna modifica)

### 16.1 Concetto
Sim2sim = far girare la **stessa policy** in un **altro** simulatore, senza riaddestrarla. Serve perché in addestramento una policy può sfruttare
le particolarità del suo simulatore (modello dei contatti, ritardi). Differenze:

| | Addestramento / `play.py` | Sim2sim |
|---|---|---|
| Fisica | `mujoco-warp` (GPU, molti robot) | MuJoCo normale (CPU, un robot) in `unitree_mujoco` |
| Chi esegue la policy | `play.py`, stesso processo | programma esterno via rete (DDS) |
| Osservazioni | calcolate da mjlab | ricostruite dai messaggi `LowState` |

Ciclo del controllore esterno: leggere `rt/lowstate` -> costruire le 83 osservazioni -> eseguire la rete -> convertire azioni in target -> inviare `rt/lowcmd`.

### 16.2 Cosa c'è in `unitree_rl_mjlab/deploy/robots/r1/` **[verificato]**
`main.cpp`, `src/State_RLBase.cpp`, `include/Types.h`, `config/config.yaml` (FSM Passive -> FixStand -> Velocity con joystick, FixStand porta i giunti alla posa
di default in 3 s con guadagni diversi), `config/policy/velocity/v0/params/deploy.yaml`. La libreria C++ `isaaclab` è in `deploy/include/isaaclab/`.
Il C++ usa `unitree::robot::g1::subscription::LowCmd` (tipi hg), controlla `mode_machine`, usa il DDS dominio `0` (il tuo simulatore usa il dominio `1`).

### 16.3 Le 83 osservazioni (ordine) **[verificato]**
Metadato ONNX `observation_names` = `base_ang_vel, projected_gravity, command, phase, joint_pos, joint_vel, actions`, uguale all'ordine di `deploy.yaml`.

| Osservazione | Numeri | Definizione |
|---|---|---|
| `base_ang_vel` | 3 | giroscopio IMU (sistema del busto) |
| `projected_gravity` | 3 | gravità (0,0,-1) nel sistema del busto, dal quaternione IMU |
| `command` | 3 | `[vx, vy, wz]` (nel C++: joystick, clamp ai range `lin_vel_x [-0.5,1.0]`, `lin_vel_y [-0.5,0.5]`, `ang_vel_z [-1,1]`) |
| `phase` | 2 | `sin`, `cos` di `2π·fase`, fase che avanza di `step_dt/0.6` per passo; entrambe a 0 se la norma del comando è < 0,1 |
| `joint_pos` | 24 | `q - posa_default` |
| `joint_vel` | 24 | `dq` |
| `actions` | 24 | azioni (grezze) del passo precedente |

3+3+3+2+24+24+24 = 83. Scale 1,0 e nessun clipping. Nel training l'actor ha rumore sulle osservazioni e `history_length=1`.

### 16.4 Giunti **[verificato]**
- La policy comanda 24 giunti: 12 gambe, `waist_roll`, `waist_yaw`, 5 per braccio. Indici nel messaggio `LowCmd`: `[0..13, 15..19, 22..26]`
  (coincidono con `R1_JOINT_TO_IDL` del bridge e con `ALL_JOINTS` di `r1_leg_example.py`). L'ordine esatto è nel metadato ONNX `joint_names`.
- Il modello del training (`src/assets/robots/unitree_r1/xmls/r1.xml`) ha 24 giunti + `floating_base_joint`. Il modello di `unitree_mujoco` (`R1_C++.xml`) ha
  **29 attuatori**: i 5 extra (`waist_pitch` 14, polsi `pitch`/`yaw` 20, 21, 27, 28) non sono comandati dalla policy e vanno tenuti a 0 con guadagni di tenuta.

### 16.5 Da azione a comando motore
`q_target = posa_default + azione × scala`, poi PD con `kp`, `kd`.
- Guadagni e posa di default: `deploy.yaml`, metadati ONNX e `r1_constants.py` **coincidono** (gambe e vita 100/2, caviglie 40/2, spalle pitch e roll 40/2, spalla yaw, gomiti e polsi 20/1).
- **Scala delle azioni: discrepanza [verificata].** In addestramento è per giunto: `R1_ACTION_SCALE = 0,25 × effort_limit / stiffness` (`r1_constants.py`):
  anche, ginocchia, vita 0,15; caviglie 0,3125; spalle pitch e roll 0,375; spalla yaw, gomiti, polsi 0,4125. `deploy.yaml` ha invece **0,25 per tutti**
  (differenze fino al 40%). Non si sa perché. Il valore corretto è nel metadato ONNX `action_scale`: lo script lo usa. Non usare la scala di `deploy.yaml`.

### 16.6 Tempi
Fisica `timestep=0.005`, `decimation=4`, `episode_length_s=20` (training): policy a 50 Hz (`step_dt=0.02`). `unitree_mujoco` ha `SIMULATE_DT=0.005` (coincide).
In training il PD è ricalcolato a ogni passo fisico; il bridge (`LowCmdHandler`) calcola la coppia `tau + kp(q_cmd - q) + kd(dq_cmd - dq)` **solo quando arriva
un messaggio** e poi la mantiene: il controllore deve ripubblicare ogni 5 ms. (Deduzione dal codice, ancora da confermare con la prova a terra.)

### 16.7 Metadati incorporati nell'ONNX **[verificato]**
Chiavi: `action_scale`, `command_names`, `joint_damping`, `observation_names`, `joint_stiffness`, `default_joint_pos`, `joint_names`, `run_path`.
Ingresso `obs` `[1, 83]` float32, uscita `actions` `[1, 24]`. Lettura con `onnxruntime`: `session.get_modelmeta().custom_metadata_map`.

### 16.8 Cose non ancora verificate
- Che i modelli fisici siano equivalenti (training: `r1.xml`; sim2sim: `R1_C++.xml`): massa, attrito, limiti di coppia possono differire. È ciò che il sim2sim mette alla prova.
- Che l'IMU sia nello stesso punto nei due modelli (in `R1_C++.xml` il sito `imu` è sul pelvis; nel training non è stato controllato).
- Che l'ONNX includa la normalizzazione degli ingressi (probabile, non confermato).
- Come parte il robot in `unitree_mujoco`: con la banda elastica attiva (`ENABLE_ELASTIC_BAND=True`) resta appeso. Tasti della banda nella finestra MuJoCo: `7` accorcia, `8` allunga, `9` attiva/disattiva.

---

## 17. Controllore Python della policy e primo test (`--dry-run`)

### 17.1 Scelta del nome e della posizione
File: `~/workspace/unitree_sdk2_python/example/r1/low_level/r1_velocity_policy_controller.py`.
Gli altri esempi si chiamano `r1_*_example.py`; questo non è un esempio didattico ma un **controllore** che esegue una **policy** addestrata
su un task di **velocità**, quindi `r1_velocity_policy_controller.py` (distinguibile da eventuali policy di altro tipo, es. imitazione). Sta in `low_level/` perché pubblica `LowCmd`.

### 17.2 Installazione di onnxruntime (ambiente del simulatore, non quello di training)
```bash
cd ~/workspace/unitree_sdk2_python
.venv/bin/python -m pip install onnxruntime     # installata onnxruntime 1.31.1; numpy 2.4.6 e mujoco 3.16.0 invariati
```
(Ambiente `unitree_sdk2_python/.venv`: Python 3.11.17, `cyclonedds 0.10.2`, `mujoco 3.16.0`, `unitree_sdk2py` in modalità editabile. Nota: l'ambiente di training
`unitree_rl_mjlab/.venv` ha invece `mujoco 3.5.0`.)

### 17.3 Come funziona lo script
1. Legge dall'ONNX ordine dei giunti, posa di default, `kp`, `kd`, scala delle azioni.
2. **Fase di avvio** (`--stand-time`, default 3 s): dal punto di partenza alla posa di default con andamento `smoothstep`.
3. **Fase policy**: ogni 4 passi da 5 ms (20 ms, 50 Hz) costruisce le 83 osservazioni, esegue la rete, `target = default + azione × scala`;
   ripubblica il comando ogni 5 ms. La fase del passo avanza di `0,02/0,6` ogni passo di policy e vale (0,0) se `|comando| < 0,1`.
4. Tiene a 0 i 5 giunti extra: `waist_pitch` (100/2), polsi `pitch`/`yaw` (20/1).
5. Comando `[vx, vy, wz]` da riga di comando (`--vx --vy --wz`), limitato a `[-0.5,1.0]`, `[-0.5,0.5]`, `[-1,1]`, con rampa di 2 s da 0.
6. **Sicurezza**: se la gravità proiettata `z` supera `-cos(1.0) ≈ -0.54` (busto inclinato di oltre 1 rad) smette di comandare e smorza tutti i motori (`kp=0`, `kd=3`).
7. `--dry-run`: la rete gira e stampa, ma i motori ricevono sempre la posa di default.
Gravità proiettata dal quaternione `(w,x,y,z)`: `-[2(xz-wy), 2(yz+wx), 1-2(x²+y²)]`.

### 17.4 Verifiche offline (senza simulatore)
`python -m py_compile`; 24 indici giunto corrispondenti al bridge; osservazione `(1, 83)` float32; robot dritto -> gravità `(0,0,-1)`;
con busto ruotato di +30° attorno a `y` -> gravità `(0.5, 0, -0.866)`, confermata da `scipy`
(`Rotation.from_quat([x,y,z,w]).inv().apply([0,0,-1])`). Nota: nel primo tentativo avevo stampato un valore "atteso" col segno sbagliato
(`x=-0.5`); era sbagliata l'aspettativa, non il codice (ruotando +30° attorno a `y` l'asse avanti del robot punta verso il basso, quindi la gravità ha componente `+x`).
Il file era già in LF (0 CR).

### 17.5 Esecuzione del test `--dry-run` (passo 1 della prova)
Simulatore (in background, con finestra su WSLg) e controllore (il `echo |` risponde al `input()` iniziale):
```bash
V=~/workspace/unitree_sdk2_python/.venv/bin/python
POL=~/workspace/unitree_rl_mjlab/logs/rsl_rl/r1_velocity/2026-10-28_09-49-03_lungo1/policy.onnx
cd ~/workspace/unitree_mujoco/simulate_python
nohup $V unitree_mujoco.py > ~/sim_r1.log 2>&1 &
cd ~/workspace/unitree_sdk2_python/example/r1/low_level
echo | timeout 20 $V -u r1_velocity_policy_controller.py $POL --dry-run > ~/ctrl_r1_dry.log 2>&1
# per chiudere tutto:
pkill -f "python unitree_mujoco.py"; pkill -f r1_velocity_policy_controller
```
Nota pratica: al primo tentativo il log del controllore era vuoto perché Python non scarica `stdout` su file se non termina; con `python -u` (non bufferizzato) funziona.

**Risultati [verificati]**
- Comando nullo (`--dry-run`): il robot raggiunge la posa di default (`|q-default|max` = 0,02 rad), gravità `z` = -1,00 (dritto),
  azione massima assoluta costante a 0,81 (osservazioni ferme -> azione stabile). Nessuna caduta.
- Con `--vx 0.3` (`--dry-run`): la rampa porta il comando a 0,15 dopo 1 s e a 0,30 dopo 2 s; le azioni cambiano e **oscillano periodicamente**
  (massimo 1,04-1,75, ciclo di circa 3 s di stampa), mentre il robot, che non riceve le azioni, resta fermo (`|q-default|max` = 0,02).
  Significa che la rete **reagisce al comando** e produce un andamento periodico, coerente con una camminata (periodo del passo 0,6 s).
- Il simulatore + controllore usano ~1 GB di RAM in più in WSL (misurato: da 0,66 a 1,7 GB). Chiuso tutto alla fine (0 processi rimasti).

**Cosa NON dimostra:** che le osservazioni coincidano con quelle di mjlab; che la camminata regga in `unitree_mujoco`. Si vede solo con i passi successivi.

### 17.6 Prossimi passi della prova (non ancora fatti)
2. Senza `--dry-run`, robot ancora appeso alla banda elastica: la rete comanda i giunti, si osserva se i movimenti hanno senso.
3. A terra: spegnere la banda (tasto `9` nella finestra MuJoCo; `7`/`8` accorciano/allungano), provare con `--vx 0.3`.
4. Se cade o si muove male: confrontare le osservazioni con quelle che mjlab calcola davvero per lo stesso stato (causa tipica: ordine o scale), controllare il modello fisico (massa, attrito, coppie) e la frequenza di ripubblicazione.
5. Poi: committare lo script nel repo `unitree-r1-experiments` (con `./sync.sh`), aggiungere il `policy.onnx` o come ottenerlo.
(I punti 2 e 3 sono stati poi eseguiti: vedi 17.7.)

### 17.7 Prova con controllo reale: appeso e poi a terra (sim2sim riuscito)

**Passo 2 (lanciato da Claude), robot appeso alla banda, senza `--dry-run`, `--vx 0.3`, 23 s di policy [verificato]:**
- Lo scostamento massimo dalla posa di default sale a 0,19 rad dopo 1 s e poi oscilla tra 0,08 e 0,33 rad (nel `--dry-run` era 0,02): i motori seguono le azioni.
- Gravità `z` sempre -1,00; la sicurezza (smorzamento) non è scattata. Con il robot appeso questo non dice nulla sull'equilibrio.
- Processi chiusi a fine prova (0 rimasti).

**Passo 3 (lanciato dall'utente, nella finestra MuJoCo), a terra:**
Comandi, in due terminali Ubuntu:
```bash
# terminale 1: simulatore
cd ~/workspace/unitree_mujoco/simulate_python
source ~/workspace/unitree_sdk2_python/.venv/bin/activate
python unitree_mujoco.py
# terminale 2: controllore (con la finestra MuJoCo già aperta); si preme Invio quando lo chiede
cd ~/workspace/unitree_sdk2_python/example/r1/low_level
source ../../../.venv/bin/activate
python r1_velocity_policy_controller.py \
  ~/workspace/unitree_rl_mjlab/logs/rsl_rl/r1_velocity/2026-10-28_09-49-03_lungo1/policy.onnx --vx 0.3
```
**Osservazioni dell'utente:** "le gambe si alternano, ho provato a terra e il robot fa dei passettini e cammina."
**Numeri stampati dal controllore (57 s di policy)** [riportati dall'utente]:
- Gravità `z` tra -0,97 e -1,00 per tutta la prova: busto sempre dritto, nessuna caduta, la sicurezza non è scattata.
- `|q-default|max` (scostamento massimo dei giunti dalla posa di default): ~0,07 a riposo, 0,30-0,37 nei primi 6 s, poi 0,13-0,33 rad.
- `|azione|max`: picchi iniziali alti (2,79 a 1 s, 3,45 a 3 s, **4,70 a 4 s**), poi circa 0,9-2,5. Il transitorio iniziale (primi ~6 s) è più ampio:
  non è noto se coincida con l'istante in cui l'utente ha spento la banda (non registrato nel log).
- Nel log stampato una volta al secondo l'azione massima si ripete **ogni 3 righe** (es. 1,74 / 1,13 / 0,96 / 1,83 ...). È un effetto di
  campionamento (*aliasing*), non un difetto: il ciclo del passo dura 0,6 s, cioè 1,667 cicli al secondo; campionando una volta al secondo la fase
  avanza di 0,667 cicli e dopo 3 campioni (3 s) torna uguale. Conferma che il periodo del passo è quello atteso (0,6 s).

**Conclusione [verificata dall'utente a vista]:** il sim2sim funziona: la policy addestrata in `mjlab` (MuJoCo-Warp) fa camminare l'R1 anche in `unitree_mujoco`
(MuJoCo CPU con bridge DDS), con le osservazioni ricostruite dal `LowState` e la scala per giunto letta dall'ONNX.

**Non ancora misurato:** la velocità reale (non è registrata la posizione del robot nel mondo; `LowState` non la contiene), se segue davvero 0,3 m/s,
se i passi sono "più piccoli" rispetto a `play.py`, il comportamento con altri comandi (`--vx` 0,5-1,0, negativo, `--vy`, `--wz`), a comando zero e con spinte.

### 17.8 Salvataggio del lavoro nel repo `unitree-r1-experiments`

Perché serve: lo script `r1_velocity_policy_controller.py` viveva solo nel clone `~/workspace/unitree_sdk2_python` come file nuovo non tracciato (`??` in `git status`).
Il repo `unitree-r1-experiments` contiene solo i file modificati o nuovi rispetto ai due repo ufficiali; `sync.sh` li copia dai cloni.

Comandi usati:
```bash
cd ~/unitree-r1-experiments
./sync.sh -n      # anteprima: elenca i file che copierebbe (senza toccare nulla)
./sync.sh         # copia davvero
git status --short
git add README.md unitree_sdk2_python/example/r1/low_level/r1_velocity_policy_controller.py
git commit -m "Aggiunge r1_velocity_policy_controller (camminata R1 con policy ONNX) e aggiorna il README"
```
Esito [verificato]: l'anteprima elencava 7 file, di cui solo il nuovo script era davvero nuovo (gli altri 6 erano già nel repo e identici: `git status` non mostrava altro).
Il file copiato ha 0 caratteri CR (terminazioni LF, coerente con `.gitattributes`).
Commit **`270d300`**. Subito dopo, `git status -sb` dava `main...origin/main [ahead 1]`: i commit fino a `1eee956` erano già sul remoto, `270d300` **non ancora pushato**.

Il README del repo era in parte obsoleto e l'ho aggiornato (stile: italiano senza accenti, apostrofi):
- descrizione iniziale: non più solo esempi a basso livello, ma anche la camminata con policy;
- "copia i sei file" -> "copia i file modificati o nuovi" (`sync.sh` li rileva da solo);
- nuova sezione **"Far camminare l'R1 con una policy addestrata"**: comando di addestramento, `pip install onnxruntime`, esecuzione con `--dry-run` e con `--vx 0.3`,
  uso della banda elastica (tasti `9`, `7`, `8`) e limiti dei comandi;
- nuova voce per lo script nella sezione "Cosa è stato cambiato", con la nota sulla scala delle azioni letta dall'ONNX invece che da `deploy.yaml`;
- sezione "Limiti noti": gli esempi a basso livello restano appesi alla banda; la policy cammina a terra senza banda (a vista, `--vx 0.3`);
  velocità reale e altri comandi non misurati; il PD del bridge calcola la coppia solo all'arrivo di un `LowCmd`; nessuna prova sul robot reale.

**Decisione sul `policy.onnx` (845 KB):** in questo commit non c'era; è stato poi aggiunto (vedi 17.9) su decisione dell'utente.

Per pubblicare: `! cd ~/unitree-r1-experiments && git push`. (Dopo il commit `270d300`, `git status -sb` mostrò `[ahead 1]` per il commit successivo: `270d300` era già stato pushato dall'utente nel frattempo.)

### 17.9 Salvare anche la parte `unitree_rl_mjlab` (versioni, comandi, parametri, policy)

**Domanda dell'utente:** perché nel repo non c'è nulla di `unitree_rl_mjlab`? Nessuno dei suoi script ha senso di essere pushato?
**Risposta:** il repo contiene solo file modificati o nuovi rispetto ai repo ufficiali e `sync.sh` controlla solo `unitree_mujoco` e `unitree_sdk2_python`.
Di `unitree_rl_mjlab` non è stato modificato né aggiunto nessun file (verificato: `git diff` vuoto; `git status` mostra solo cartelle `__pycache__`; `.venv` e `logs/`
sono ignorati). Tutto è stato fatto con gli script ufficiali e opzioni da riga di comando. (Chiarimento anche: Claude non ha mai fatto `git push`, non avendo
credenziali GitHub; i push li fa l'utente.)
Quello che vale la pena salvare non è codice ma **ciò che serve a ripetere la prova**: il commit esatto del clone (`1425b15`, 13 aprile 2026), le versioni che funzionano
(le quattro incompatibilità), i comandi di training e `play.py`, i parametri del run (`agent.yaml`, `env.yaml`) e la policy.
Non si è esteso `sync.sh` a `unitree_rl_mjlab`: nel clone ci sono solo `__pycache__` e i documenti da salvare sono scritti a mano.

**Decisioni dell'utente:** includere il `policy.onnx` (sì); cartella `unitree_rl_mjlab/` (nome confermato).

Verifica dei file prima di copiarli [verificata]: nessun percorso o nome utente dentro `agent.yaml` (1 KB; contiene solo `wandb_project: mjlab`, mai usato) né `env.yaml` (38 KB, 1491 righe);
nessun segreto. `policy.onnx` copiata identica (`cmp`).

Versioni dell'ambiente di training (letto con `importlib.metadata`, perché `uv` non era nel `PATH` della shell non interattiva: sta in `~/.local/bin/uv`):
`mjlab 1.2.0`, `mujoco 3.5.0`, `mujoco-warp 3.5.0`, `warp-lang 1.12.0`, `torch 2.14.1` (build `+cu130` ottenuta con l'indice `cu128`), `rsl-rl-lib 5.0.1`, `scipy 1.17.1`,
`onnxscript 0.7.2`, `tensorboard 2.21.0`, `wandb 0.31.0`, `numpy 2.4.6`, `tensordict 0.15.3`, Python 3.11.17.
Elenco completo con `~/.local/bin/uv pip freeze` (158 pacchetti), togliendo le righe del progetto locale (`-e`, `file://`).

Struttura creata in `~/unitree-r1-experiments/unitree_rl_mjlab/`:
```
README.md                                   commit usato, ambiente, le 4 correzioni (con la causa), comandi di train e play, avvertenza su deploy.yaml
requirements.txt                            le 7 versioni essenziali, con commenti sui pin
requirements-freeze.txt                     158 pacchetti
policies/r1_velocity_lungo1/policy.onnx     845 KB (copia identica)
policies/r1_velocity_lungo1/agent.yaml      PPO e reti
policies/r1_velocity_lungo1/env.yaml        ambiente completo
```
Il README principale è stato aggiornato: la policy ora è inclusa, i comandi usano `POL=.../unitree_rl_mjlab/policies/r1_velocity_lungo1/policy.onnx`,
e si spiega che la cartella `unitree_rl_mjlab/` non è una copia da sovrapporre a un clone. Commit **`0889328`** (0 CR, `.git` di 1,4 MB); **non ancora pushato**.
Verificato anche che `./sync.sh -n` non nomina nulla di `rl_mjlab`: non tocca la cartella.

---

## 18. Mappa dei passi (indice per chi scrive la guida)

| # | Passo | Dove nel documento |
|---|---|---|
| 1 | Capire le due strade (robot reale con `LocoClient` vs. simulazione con policy) | 1 |
| 2 | Cercare una policy pre-addestrata: non esiste per l'R1 | 2 |
| 3 | Capire `unitree_rl_gym` (Isaac Gym, fermo) vs `unitree_rl_mjlab` (MuJoCo, attivo, supporta R1) | 3 |
| 4 | Verificare la macchina: GPU, RAM, Python | 4 |
| 5 | Clonare `unitree_rl_mjlab` e leggere i requisiti | 5 |
| 6 | Capire il task `Unitree-R1-Flat`: scena, osservazioni, azioni, ricompense, PPO, actor e critic | 6 |
| 7 | Installare l'ambiente (Python 3.11 con `uv`) e correggere 4 incompatibilità di versione | 7 |
| 8 | Test di fumo (3 iterazioni) | 8 |
| 9 | Corsa breve (300 iterazioni): il robot sta in piedi ma non cammina | 9, 10 |
| 10 | Capire RL vs imitation learning e i task custom | 11 |
| 11 | Training lungo (3000 iterazioni, `lungo1`) e monitoraggio | 13, 14 |
| 12 | Verificare con `play.py`: il robot cammina | 14 |
| 13 | Pulire il repo `unitree-r1-experiments` (CRLF, commit) | 15 |
| 14 | Sim2sim: concetto e lettura del codice di deploy; discrepanza sulla scala delle azioni | 16 |
| 15 | Controllore Python della policy + test `--dry-run` | 17 |
| 16 | Prova con controllo reale: appeso, poi a terra. **Il robot cammina in `unitree_mujoco` (sim2sim riuscito)** | 17.7 |
| 17 | Salvare il lavoro: `sync.sh`, aggiornare il README, commit `270d300` (da pushare) | 17.8 |
| 18 | Salvare anche la parte di training: cartella `unitree_rl_mjlab/` con versioni, comandi, parametri e `policy.onnx`; commit `0889328` (da pushare) | 17.9 |
| 19 | **Da fare**: provare altri comandi (`--vx` 0,6, negativo, `--vy`, `--wz`, comando zero), misurare la velocità reale | 17.7 |
| 20 | Domande concettuali: cosa c'è nell'ONNX (schema del flusso), VLA, motion imitation da CSV, tassonomia RL / IL / ibridi | 20 |
| 21 | A1: lettura delle ricompense di `Unitree-R1-Flat`; mappa dei prossimi passi | 21, 22 |
| 22 | PPO, `play.py`, `agent.yaml`; file di contesto `AGENTS.md` nel repo | 23 |

Strumenti e ambienti coinvolti: Windows 11 + WSL2 Ubuntu; due ambienti Python separati
(`unitree_rl_mjlab/.venv`: training, `mujoco 3.5.0`, `warp-lang 1.12.0`, PyTorch con GPU;
`unitree_sdk2_python/.venv`: simulatore e controllore, `mujoco 3.16.0`, `onnxruntime`, `unitree_sdk2py`).

---

## 19. Glossario (per chi scrive il tutorial)

| Termine | Significato in questo progetto |
|---|---|
| **Policy** | La rete neurale che decide le azioni a partire dalle osservazioni. Qui: un MLP 512-256-128 con 83 ingressi e 24 uscite, salvata come `policy.onnx`. |
| **Reinforcement learning (RL)** | Addestramento per tentativi guidato da una funzione di ricompensa, senza dimostrazioni. |
| **Imitation learning (IL)** | Addestramento a partire da dimostrazioni di un esperto (supervisionato). Un ibrido è il *motion tracking*: RL con ricompensa che premia l'aderenza a un movimento di riferimento. |
| **Task** | Ambiente + osservazioni + azioni + ricompense + comandi, registrato con un nome (es. `Unitree-R1-Flat`). |
| **Ricompensa (reward)** | Punteggio a ogni istante; la policy impara a massimizzarlo. Una ricompensa mal scritta porta a *reward hacking*. |
| **PPO** | Proximal Policy Optimization: l'algoritmo di RL usato (libreria `rsl-rl`). |
| **Actor / critic** | Due reti: l'actor sceglie le azioni (è la policy esportata); il critic stima il valore delle situazioni, solo in addestramento, e può vedere informazioni extra. |
| **Osservazione** | Vettore di numeri che la policy riceve (qui 83): velocità angolare, gravità proiettata, comando, fase del passo, posizioni e velocità dei giunti, ultima azione. |
| **Azione** | Vettore di 24 numeri; `target = posa_default + azione × scala` sono le posizioni obiettivo dei giunti. |
| **PD (kp, kd)** | Controllo di posizione del motore: coppia = `kp·(q_target − q) + kd·(0 − dq)`. `kp` = rigidezza, `kd` = smorzamento. |
| **Decimation** | Quanti passi fisici per ogni passo della policy: qui 4 (4 × 5 ms = 20 ms, 50 Hz). |
| **mjlab / mujoco-warp** | Framework di training e motore fisico MuJoCo su GPU; simula migliaia di robot in parallelo. |
| **unitree_mujoco** | Simulatore MuJoCo (CPU) con un *bridge* che espone il robot come il robot reale, via DDS. |
| **DDS** | Middleware di comunicazione (CycloneDDS) usato da Unitree: i programmi si scambiano messaggi su *topic* (`rt/lowstate`, `rt/lowcmd`). Dominio `1`, interfaccia `lo` in simulazione. |
| **LowState / LowCmd** | Messaggi di stato (posizioni, velocità dei motori, IMU) e di comando (target, `kp`, `kd`, `tau`, CRC) a basso livello. |
| **IMU** | Sensore inerziale: quaternione di orientamento e giroscopio. |
| **Gravità proiettata** | Il vettore gravità espresso nel sistema del busto: dice quanto il robot è inclinato. A robot dritto vale (0, 0, −1). |
| **ONNX / onnxruntime** | Formato di scambio per reti neurali / libreria per eseguirle fuori da PyTorch. I metadati dell'ONNX qui contengono giunti, guadagni, posa di default e scala azioni. |
| **Sim2sim** | Far girare la stessa policy in un altro simulatore, per verificare che non dipenda dalle particolarità di quello di addestramento. Prima prova prima del robot reale (sim2real). |
| **Elastic band** | Molla virtuale del simulatore che regge il robot (tasti `7`, `8`, `9`). |
| **`--dry-run`** | Modalità del controllore: la rete gira e stampa, ma i motori ricevono solo la posa di default. |
| **Aliasing (nei log)** | Stampare una volta al secondo un ciclo di 0,6 s fa apparire un andamento che si ripete ogni 3 righe; non è un difetto. |
| **CRLF / LF** | Terminazioni di riga Windows / Linux. Un `sync.sh` con CRLF non funziona in Bash. |
| **VLA (Vision-Language-Action)** | Grande modello che riceve immagini e un'istruzione in linguaggio naturale e produce azioni; di solito addestrato per imitazione di dimostrazioni. Lavora a frequenza bassa (circa 5-10 Hz) e, negli umanoidi, sta sopra una policy di basso livello come la nostra. |
| **Behavior cloning** | La forma più semplice di imitation learning: apprendimento supervisionato che copia le coppie osservazione → azione di un esperto. |
| **Motion imitation / motion tracking** | RL in cui la ricompensa premia l'aderenza a un movimento di riferimento (CSV di posizioni dei giunti); metodo classico: DeepMimic. Non è una terza famiglia: è RL con ricompensa costruita da una dimostrazione. |
| **Retargeting** | Adattare un movimento registrato (ad esempio da un umano) alle proporzioni e ai giunti di un altro robot. |
| **AMP (Adversarial Motion Priors)** | Una seconda rete giudica se il movimento "sembra" quello dei dati e dà ricompensa di conseguenza: serve uno stile, non un riferimento esatto. |
| **Teacher-student (distillazione)** | Una policy maestra addestrata con informazioni privilegiate viene copiata da una studente che vede solo i sensori reali. |
| **MPC (controllo predittivo)** | Controllo classico: a ogni passo calcola le azioni con un modello fisico; non addestra una policy. |
| **Rollout** | Fase in cui tutti i robot simulati avanzano per 24 passi con la policy attuale, producendo i dati di una iterazione (2048 × 24 = 49.152 campioni). |
| **On-policy** | Gli algoritmi come PPO usano i dati solo per la policy che li ha prodotti, poi li scartano. |
| **Vantaggio (advantage) / GAE** | `ritorno ottenuto − stima del critic`: dice se un'azione è andata meglio del previsto. GAE (`lam 0,95`) è un modo di stimarlo che bilancia bias e varianza. |
| **Clipping di PPO** | Limita a `[0,8 ; 1,2]` il rapporto tra probabilità nuova e vecchia di un'azione, per non fare passi troppo grandi (`clip_param 0,2`). |
| **Divergenza KL** | Misura di quanto è cambiata la distribuzione delle azioni; PPO adatta il learning rate per tenerla vicino a `desired_kl 0,01`. |
| **Entropia (bonus)** | Premio alla casualità della policy (`entropy_coef 0,01`) per non convergere troppo presto. |
| **`agent.yaml` / `env.yaml`** | Registrazione dei parametri di un run, scritta da `scripts/train.py`; non sono file di ingresso. |

---

## 20. Domande concettuali (seconda parte): cosa c'è dentro l'ONNX, VLA, motion imitation, tassonomia

Questa sezione raccoglie le domande dell'utente fatte dopo il commit `0889328`, con le risposte date. Nessun comando è stato
eseguito: sono tutte spiegazioni. Quello che è stato **verificato in questo progetto** è indicato; il resto è conoscenza
generale della letteratura, **non provata qui**.

### 20.1 Domanda: "la policy riceve lo stato e genera le posizioni dei giunti che prima calcolavamo a mano con sin e cos?"

Risposta: sostanzialmente sì, con tre precisazioni.

1. **Come si addestra.** RL o IL sono le due strade principali. Questa policy è stata addestrata solo con RL (PPO), senza dimostrazioni.
2. **Cosa entra nell'ONNX.** Non solo lo stato letto dal robot. Gli 83 ingressi sono:
   - misurati: velocità angolare del busto, gravità proiettata, posizione e velocità dei 24 giunti;
   - forniti dall'utente: comando di velocità (`--vx --vy --wz`) e fase del passo (sin/cos, periodo 0,6 s);
   - memoria: l'ultima azione scelta dalla rete.
3. **Cosa esce.** 24 numeri che **non sono posizioni dei giunti** ma correzioni rispetto alla posa di default, in unità normalizzate:

   `q_target = posa_default + azione × scala_del_giunto`

   Poi il PD (`kp`, `kd`) calcola la coppia. La rete decide "dove spingere ogni giunto", il PD fa il lavoro fisico. Il controllore
   `r1_velocity_policy_controller.py` fa solo da traduttore: costruisce gli ingressi, chiama la rete, applica la formula e pubblica il `LowCmd`.

Confronto con sin/cos: negli esempi a mano (`r1_leg_example.py`) la traiettoria dipende solo dal tempo e non guarda mai il robot
(anello aperto). La policy è in **retroazione**: ogni 20 ms rilegge lo stato e decide di conseguenza, per questo mantiene l'equilibrio.
L'unico "sin/cos" rimasto è la fase del passo, che dà il ritmo ma non dice dove mettere i giunti. Nell'ONNX c'è solo l'actor; il critic è
stato scartato all'export.

Schema del flusso completo:

```
TRAINING (unitree_rl_mjlab, GPU, simulazione)         DEPLOY / SIM2SIM (unitree_sdk2_python)
 reward + PPO  ->  actor + critic  -> export           LowState (DDS) -> 83 osservazioni
                                         |                              |
                                    policy.onnx  ---------------->  onnxruntime (50 Hz)
                                                                        |
                                                  24 azioni -> q_target = default + azione*scala
                                                                        |
                                                  LowCmd (kp, kd, q_target), ripubblicato ogni 5 ms
                                                                        |
                                                  bridge: tau = kp(q_cmd-q) + kd(dq_cmd-dq) -> MuJoCo
```

### 20.2 Domanda: "tutto questo ha a che fare con i VLA?"

Risposta: sì, ma a un livello diverso. La nostra policy è la parte bassa di ciò che un VLA userebbe.

| | La nostra policy | Un VLA |
|---|---|---|
| Vede immagini | no | sì |
| Capisce il linguaggio | no | sì |
| Ingressi | propriocezione (giunti, IMU) + comando `vx, vy, wz` | immagini + testo (+ stato) |
| Compito | camminare restando in equilibrio | eseguire un compito ("prendi", "apri") |
| Addestramento | RL in simulazione | per lo più imitazione di dimostrazioni |
| Frequenza | 50 Hz | tipicamente 5-10 Hz |
| Dimensione | rete piccola (845 KB) | miliardi di parametri |

Esempi di VLA: RT-2, OpenVLA, π0, GR00T. Un VLA è troppo lento e grande per tenere in equilibrio un umanoide, quindi molti sistemi
usano due livelli: uno alto (tipo VLA) che decide cosa fare ("avanza a 0,3 m/s e gira un po'") e uno basso (come la nostra policy) che lo
trasforma in coppie. Il comando `vx, vy, wz` è il punto di contatto: oggi lo scrive l'utente con `--vx 0.3`, potrebbe scriverlo un livello
superiore. Questa architettura è nota dalla letteratura e **non è stata provata qui**. Nel task `Unitree-R1-Flat` c'è solo locomozione:
mancano camera simulata, modello VLA e un livello basso più ricco per afferrare oggetti.

### 20.3 Domanda: "posso registrare in un CSV i giunti di un applauso e premiare il robot quando li ripete?"

Risposta: sì, è la **motion imitation** (metodo classico DeepMimic). In `unitree_rl_mjlab` esistono task "Tracking" costruiti così;
da quanto emerso nelle fasi precedenti esistono solo per il G1, non per l'R1 (**non riverificato in questa sessione**).

1. **Movimento di riferimento**: CSV con una riga per istante (posizioni dei 24 giunti e di solito posa del bacino). Se viene da un
   umano va *retargettato* sull'R1.
2. **Ricompensa di tracking**: tanto più alta quanto il robot è vicino al riferimento all'istante `t`, in genere `exp(-errore²/σ)`, con errori
   su posizioni e velocità dei giunti, posizioni dei corpi (mani, piedi, bacino) e orientamento del busto.
3. **Ingresso della rete**: alle osservazioni si aggiunge il riferimento corrente o una fase `t/T`, al posto del comando `vx, vy, wz`.
4. **Addestramento**: PPO in simulazione, come ora; il CSV serve da bersaglio.

Perché non basta riprodurre il CSV: mandando le posizioni direttamente ai motori il robot cade, perché applaudire sposta il baricentro.
Con l'RL la rete impara a eseguire il movimento e a restare in piedi.

Caso dell'applauso: le mani devono toccarsi, e il solo errore sui giunti non lo garantisce. Conviene una ricompensa sulla **distanza
tra le due mani**, oppure un riferimento che porti le mani leggermente oltre il contatto.

Cosa servirebbe sull'R1: un task custom (derivato dal Tracking del G1), uno script che converta il CSV nel formato del task (`scripts/csv_to_npz.py`, già citato nella sezione 11 dal README del repo; non è stato letto, né verificato se sia solo per il G1), un controllore sim2sim che fornisca il riferimento alla rete.

**Alternativa semplice, non provata**: tenere la policy di camminata con comando zero per gambe e vita e far seguire alle braccia il CSV
via PD (come in `r1_arm_example.py`). Non è garantito che la policy mantenga l'equilibrio, perché non ha mai visto braccia muoversi così.
Esperimento di pochi minuti che mostrerebbe quanto serve l'addestramento dedicato.

### 20.4 Domanda: "quanti modi ci sono per addestrare una policy? RL, IL o motion imitation?"

Risposta: motion imitation **non è una terza categoria**, è un caso particolare di RL. Cambia da dove viene il segnale che dice
alla rete cosa è giusto.

| | **Reinforcement learning** | **Imitation learning** |
|---|---|---|
| Segnale di apprendimento | una **ricompensa** scritta dall'utente | **dimostrazioni** (coppie osservazione → azione) |
| Come impara | prova, sbaglia, migliora | copia l'esperto |
| Serve il simulatore | sì, a milioni di passi | no, bastano i dati (anche reali) |
| Serve un esperto | no | sì (teleoperazione, mocap, un'altra policy) |
| Punto debole | scrivere buone ricompense (reward hacking) | fuori dalle situazioni viste non sa cosa fare |
| Esempio qui | la nostra camminata | i VLA |

Varianti dell'IL: *behavior cloning* (apprendimento supervisionato puro), DAgger, *diffusion policy*. Varianti dell'RL: PPO, SAC e altri.

**Ibridi:**
- **Motion imitation**: impara con RL (PPO, ricompense), ma la ricompensa è costruita da una dimostrazione.
- **AMP**: una seconda rete giudica se il movimento "sembra" quello dei dati.
- **IL e poi RL**: si parte da una policy copiata dalle dimostrazioni e la si rifinisce con RL.

**Altri modi:**
- **Teacher-student (distillazione)**: la maestra, addestrata a RL con informazioni privilegiate (ad esempio l'attrito), viene copiata da una studente che vede solo i sensori reali.
- **Controllo classico/MPC**: non addestra una policy; calcola le azioni con un modello fisico a ogni passo.

| Cosa | Metodo |
|---|---|
| Camminata `Unitree-R1-Flat` (verificato) | **RL puro** |
| Applauso da CSV (ipotesi) | **RL con ricompensa da dimostrazione** (motion imitation) |
| Un VLA che prende oggetti | **IL** (di solito behavior cloning o diffusion) |

Frase mnemonica: *RL = "ti dico quanto è andata bene", IL = "ti faccio vedere come si fa", motion imitation = "ti faccio vedere come si fa e ti premio quando ci assomigli"*.

Lo stato **verificato** si limita all'RL puro usato per la camminata; il resto di questa sezione è tassonomia generale.

### 20.5 Prossimi passi possibili (non ancora richiesti)

- Leggere i task Tracking del G1 nel repo per stimare il lavoro di adattamento all'R1.
- Provare l'applauso ibrido (policy di camminata + braccia da CSV).
- Provare altri comandi di velocità e misurare la velocità reale (riga 19 della mappa).

---

## 21. A1: lettura delle ricompense di `Unitree-R1-Flat` (sola lettura, nessuna modifica)

File letti nel clone `~/workspace/unitree_rl_mjlab` (commit `1425b15`): `src/tasks/velocity/velocity_env_cfg.py` (ricompense, terminazioni,
curriculum, comandi, valori comuni a tutti i robot), `src/tasks/velocity/mdp/rewards.py` (le funzioni), `src/tasks/velocity/mdp/curriculums.py`,
`src/tasks/velocity/config/r1/env_cfgs.py` (le sole parti specifiche dell'R1). Tutto ciò che segue è **letto dal codice**; le ipotesi sul
comportamento osservato sono segnate come tali.

### 21.1 Come è organizzato
- Le ricompense sono definite **una volta sola, per tutti i robot** (`make_velocity_env_cfg`). Il file dell'R1 non le riscrive: imposta solo ciò che
  dipende dal robot (nomi dei corpi e dei siti dei piedi, tolleranze del termine `pose`) e **aggiunge** `self_collisions`.
- Ogni termine è `peso × funzione(...)`. Il reward totale a ogni passo è la somma. Termini a peso positivo si massimizzano, a peso negativo sono penalità.
- Due tipi di forma: **a campana** `exp(-errore/σ²)` (vale 1 se l'errore è zero, scende verso 0; non esplode) e **penalità quadratiche** (crescono con l'errore).

### 21.2 Tabella dei 17 termini (peso, cosa misura)

| Termine | Peso | Cosa fa |
|---|---|---|
| `track_linear_velocity` | +1,0 | `exp(-(errore_xy² + 2·vz²)/0,25)`: segue `vx, vy` comandati nel sistema del busto e penalizza il moto verticale |
| `track_angular_velocity` | +1,0 | `exp(-(errore_wz² + 0,05·(wx²+wy²))/0,5)`: segue `wz` e scoraggia il rollio/beccheggio del busto |
| `pose` | +1,0 | `exp(-media(errore²/σ²))` su tutti i giunti rispetto alla posa di default, con σ diversa per giunto e per regime di velocità |
| `foot_gait` | +0,5 | premia i piedi in contatto/in aria al momento giusto del ciclo (vedi 21.4) |
| `body_orientation_l2` | −1,0 | inclinazione del busto (`torso_link`): quadrato delle componenti xy della gravità proiettata |
| `body_ang_vel` | −0,05 | velocità angolari xy del busto al quadrato |
| `angular_momentum` | −0,025 | modulo² del momento angolare di tutto il corpo (incoraggia l'oscillazione naturale delle braccia) |
| `is_terminated` | **−200** | penalità una tantum quando l'episodio termina per caduta |
| `joint_acc_l2` | −2,5e-7 | accelerazioni dei giunti (movimento dolce) |
| `joint_pos_limits` | −10 | avvicinamento ai limiti articolari |
| `action_rate_l2` | −0,05 | variazione dell'azione da un passo all'altro (anti-tremolio) |
| `foot_clearance` | −1,0 | scarto dall'altezza target dei piedi (0,10 m) pesato dalla loro velocità |
| `foot_slip` | −0,25 | velocità xy² dei piedi mentre toccano terra |
| `soft_landing` | −1e-3 | forza d'impatto all'atterraggio |
| `stand_still` | −1,0 | con comando ≈ 0: somma dei quadrati degli scarti dei giunti dalla posa di default |
| `self_collisions` | −1,0 | contatti tra parti del robot sopra 10 N (aggiunto dal file dell'R1) |
| (non usati) | | `feet_air_time` e `feet_swing_height` sono **definite** in `rewards.py` ma **non sono nel dizionario** delle ricompense: non contano nel training |

Nota: i termini `is_terminated`, `joint_acc_l2`, `joint_pos_limits`, `action_rate_l2` vengono dalla libreria `mjlab`; le altre funzioni sono in `rewards.py`.

### 21.3 I termini che definiscono "cosa" deve fare il robot
- **Seguire la velocità**: i due termini a campana con peso 1. Con `std² = 0,25` per la lineare: errore di 0,5 m/s dà `exp(-1) ≈ 0,37`, errore di 0,1 m/s dà
  `≈ 0,96`. La funzione è dolce, quindi un robot lento ma regolare prende comunque molta ricompensa.
- **Restare in piedi**: `body_orientation_l2` e soprattutto `is_terminated = −200`. Una caduta costa quanto centinaia di passi di ricompensa buona, quindi la rete
  impara presto a non cadere. Terminazione `fell_over`: inclinazione sopra 70° (`bad_orientation`, 70°), più `time_out` a 20 s.
- **Camminare con uno stile**: vedi 21.4 e 21.5.

### 21.4 `foot_gait`: il metronomo
Codice (`feet_gait`): `fase_globale = (passi_episodio × dt) / periodo`, con **periodo 0,6 s**; ogni piede ha un offset (`[0,0 ; 0,5]`, cioè i due piedi sfasati di mezzo ciclo);
un piede "deve essere a terra" se la sua fase è `< 0,56`. La ricompensa è la **frazione di piedi il cui contatto reale coincide con quello atteso** (0..1), azzerata
se il comando è quasi nullo (`< 0,1`). Con soglia 0,56 e sfasamento 0,5 c'è un breve doppio appoggio (circa il 12 % del ciclo in totale).
Questo è lo stesso orologio che entra nelle osservazioni come `phase` (sin/cos con periodo 0,6 s), ed è il motivo per cui il controllore usa `GAIT_PERIOD = 0.6`:
**la policy ha imparato a camminare seguendo un ritmo e la rete lo vede**. Non è verificato qui, ma la fase parte da zero a ogni episodio in training; il nostro controllore
la fa partire quando parte la policy.

### 21.5 `pose` (il termine più sottile) e le braccia
`variable_posture` confronta ogni giunto con la **posa di default** e usa tre regimi, in base a `|v_lineare| + |wz|` del comando:
- sotto la soglia 0,1 → **standing**, σ = 0,05 per tutti (rigidissimo, il robot deve restare quasi fermo);
- tra 0,1 e 1,5 → **walking**;
- oltre 1,5 → **running**.

Tolleranze σ del regime walking nel file dell'R1 (in radianti; più piccola = più severo):

| Giunti | σ walking |
|---|---|
| hip_pitch, knee | 0,5 (i più liberi: servono per il passo) |
| hip_roll, hip_yaw, ankle_pitch, waist_yaw | 0,15 |
| ankle_roll, waist_roll | 0,1 |
| shoulder_pitch | 0,15 |
| shoulder_roll, shoulder_yaw, elbow, wrist | 0,1 |

I commenti nel file dicono che le braccia hanno "libertà moderata per un'oscillazione naturale", ma con σ = 0,1 rad le braccia restano **vicine alla posa di default**.
**Conseguenza per l'applauso (ipotesi coerente con il codice, non provata):** `pose` e `stand_still` penalizzano proprio i movimenti di braccia che servirebbero a
battere le mani. Un task di applauso dovrebbe cambiare o disattivare questi termini sulle braccia.

### 21.6 Cosa spiega e cosa non spiega, rispetto a ciò che abbiamo visto
- I **passettini** (da verificare): nessun termine premia la **lunghezza** del passo. Si premia solo la velocità del busto, il ritmo (0,6 s), l'altezza di
  sollevamento (0,10 m) e la dolcezza. Passi corti e frequenti ottengono la stessa ricompensa di passi lunghi se la velocità è giusta; in più `pose` tiene `hip_pitch`
  e ginocchia entro circa 0,5 rad. È un'ipotesi: non è stato misurato se il passo nel nostro sim2sim sia più corto che in `play.py`.
- `track_linear_velocity ≈ 0,75` a fine training: invertendo `exp(-e/0,25) = 0,75` l'errore quadratico medio è circa 0,07, cioè circa 0,27 m/s di scarto.
- `foot_gait ≈ 0,44`: il termine vale al massimo 1 e viene azzerato quando il comando è sotto la soglia, quindi il valore medio sull'intero batch (che include
  ambienti a comando nullo) è più basso del valore che avrebbe durante la camminata. Interpretazione non verificata.

### 21.7 Comandi e curriculum (spiega i limiti del controllore)
- Comando `twist`: nuovo comando ogni **3-8 s**; il **5 %** degli ambienti riceve comando nullo (`rel_standing_envs = 0,05`); `heading_command = True`
  (con rigidezza 0,5: la componente `wz` è derivata dall'errore di direzione, non campionata direttamente).
- Intervalli di default `vx ∈ (−1,2)`, `vy ∈ (−1,1)`, `wz ∈ (−1,1)`, ma il **curriculum `command_vel`** parte da `vx ∈ (−0,5, 1,0)`, `vy ∈ (−0,5, 0,5)`, `wz ∈ (−1, 1)`
  e passa a `vx ∈ (−1, 2)`, `vy ∈ (−1, 1)` solo dopo `common_step_counter > 5000 × 24 = 120.000`.
- Il nostro training ha fatto 3000 iterazioni × 24 passi = **72.000** passi, quindi, **se `common_step_counter` conta un passo per ogni `env.step`** (non
  verificato nel codice di mjlab), la seconda fase **non è mai stata raggiunta**. Questo coincide con i limiti del controllore (`vx −0,5..1,0`, `vy −0,5..0,5`, `wz −1..1`)
  e vuol dire che comandi fuori da quegli intervalli (ad esempio `--vx 1.5`) non sono mai stati visti dalla policy.
- In `play.py` (`play=True`) l'ambiente cambia: niente rumore sulle osservazioni dell'actor, niente spinte (`push_robot` rimosso), nessun curriculum, episodio praticamente
  infinito, e per l'R1 piatto `wz` limitato a ±0,5. **Nel training c'erano invece rumore e spinte**: la policy è addestrata a essere più robusta di ciò che vede in `play.py`.

### 21.8 Cosa si impara per scrivere ricompense proprie
1. Una buona ricompensa mescola **un obiettivo** (seguire la velocità) con **molti vincoli di stile** (liscezza, equilibrio, scivolamento, collisioni).
2. Le forme a campana sono sicure: non esplodono e danno gradiente anche lontano dal bersaglio.
3. Le penalità hanno pesi molto diversi (da −1e-3 a −200): l'ordine di grandezza conta quanto il segno.
4. Molti termini sono **attivati solo con comando non nullo** (`command_threshold`), per non penalizzare il robot fermo.
5. Termini definiti ma non registrati non contano (`feet_air_time`, `feet_swing_height`): per usarli basta aggiungerli al dizionario.

---

## 22. Mappa dei prossimi passi (aggiornata)

| ID | Tema | Stato | Note |
|---|---|---|---|
| A1 | Leggere le ricompense di `Unitree-R1-Flat` | **fatto** (sezione 21) | |
| A2 | Aprire l'ONNX: la normalizzazione delle osservazioni è incorporata? | da fare | oggi solo inferenza; `obs_normalization: true` in `agent.yaml` |
| A3 | Randomizzazione del dominio, eventi (`push_robot`, attrito, massa), osservazioni con rumore | da fare | si legge in `velocity_env_cfg.py` (eventi, osservazioni) |
| A4 | Struttura di un task mjlab (scena, osservazioni, azioni, comandi, terminazioni) | da fare | prerequisito del task custom |
| B1 | Altri comandi: zero, `--vx 0.6`, `--vx -0.3`, `--wz 0.5`, `--vy 0.3` | da fare | restare dentro i limiti del curriculum (21.7) |
| B2 | Misurare la velocità reale (posizione del bacino da MuJoCo) | da fare | `LowState` non ha la posizione nel mondo |
| B3 | Spinte e robustezza | da fare | |
| B4 | Applauso ibrido (policy a comando zero + braccia da CSV) | da fare | `pose` penalizza le braccia: aspettarsi instabilità |
| B5 | Confronto `r1.xml` (mjlab) e `R1_C++.xml` (`unitree_mujoco`) | da fare | spiegherebbe differenze di passo |
| C1 | Task custom di motion imitation (applauso) | da fare | `scripts/csv_to_npz.py` esiste; i task Tracking sono da leggere (A4) |
| C2 | Terreni irregolari, gradini (task rough) | da fare | |
| C3 | Livello alto sopra la camminata (verso i VLA) | idea | |
| C4 | Robot reale: sola analisi dei rischi | idea | |
| C5 | Più seed e training più lunghi | idea | |
| doc | Aggiungere alla guida: sezione PPO, `play.py`, `agent.yaml` | **fatto** | sezione 23 |

---

## 23. PPO, `play.py` e `agent.yaml` (spiegazioni date in chat, ora messe a verbale)

Fonti: spiegazione data all'utente + lettura di `agent.yaml` (copia in `unitree_rl_mjlab/policies/r1_velocity_lungo1/`), `scripts/play.py` e `scripts/train.py`
del clone `unitree_rl_mjlab` (commit `1425b15`). La teoria di PPO è **conoscenza generale** e non è stata ricontrollata sul codice di `rsl-rl`; i parametri sono
quelli reali del run `lungo1`.

### 23.1 PPO (Proximal Policy Optimization)
**Problema:** la rete sceglie azioni, i punteggi arrivano dopo migliaia di passi e nessuno dice quale azione fosse giusta. Servono pesi che rendano più probabili
le azioni che hanno portato a punteggi alti (*policy gradient*). PPO ne è una versione stabile.

1. **La policy in training è una distribuzione.** La rete dà la **media** di una gaussiana e l'azione viene estratta a caso intorno ad essa
   (`std_type: scalar`, `init_std: 1,0`; a fine training la std dell'azione era circa 0,37). Il rumore serve a esplorare. Nel deploy si usa di norma solo la media
   (non verificato sul codice dell'export; l'ONNX ha un'unica uscita da 24 numeri).
2. **Ciclo di una iterazione:**
   - **raccolta (rollout):** 2048 robot × 24 passi (`num_steps_per_env: 24`) = **49.152 esperienze**;
   - **valutazione:** per ogni passo si calcola il *vantaggio*;
   - **aggiornamento:** 5 epoche (`num_learning_epochs`) su 4 mini-batch (`num_mini_batches`) = 20 passi di gradiente (Adam);
   - i dati vengono **scartati** (algoritmo *on-policy*). Su 3000 iterazioni sono circa 147 milioni di passi di simulazione: per questo servono molti robot in parallelo su GPU.
3. **Ritorno, critic, vantaggio.** Il *ritorno* è la somma delle ricompense future con sconto `gamma = 0,99` (dopo circa 100 passi, cioè 2 s a 50 Hz, una ricompensa conta già poco).
   Il **critic** stima il ritorno atteso da uno stato (solo in training; non è nell'ONNX). Il **vantaggio** è `ritorno ottenuto − stima del critic`: positivo → azione meglio del previsto,
   da rendere più probabile. **GAE** (`lam = 0,95`) è un modo di calcolarlo che bilancia bias e varianza.
4. **"Proximal" = cambiamenti limitati.** Si calcola il rapporto `r = P_nuova(azione) / P_vecchia(azione)` e si massimizza `r × vantaggio` con `r` **tagliato** in `[1−0,2 ; 1+0,2]`
   (`clip_param: 0,2`): quando la policy è già cambiata abbastanza, il gradiente si annulla. In più il **learning rate è adattivo** (`schedule: adaptive`, `desired_kl: 0,01`, partenza `learning_rate: 0,001`):
   si abbassa se la distribuzione cambia troppo (divergenza KL), si alza se cambia poco.
5. **Perdita totale** = surrogato con clipping (actor) + errore del critic (`value_loss_coef: 1,0`) + bonus di entropia (`entropy_coef: 0,01`, evita di convergere troppo presto);
   gradiente limitato a `max_grad_norm: 1,0`.
6. **Normalizzazione delle osservazioni:** `obs_normalization: true` per actor e critic. Il controllore passa all'ONNX le osservazioni **grezze** e il robot cammina: indizio che la
   normalizzazione sia già dentro l'ONNX, **non verificato** (voce A2 della mappa).
7. **Limiti:** poco efficiente nei dati (on-policy, rimediato dalla simulazione parallela); sensibile alla scrittura delle ricompense (*reward hacking*); non adatto a poche esperienze reali
   (da qui simulazione, sim2sim, sim2real).

### 23.2 `play.py` (clone ufficiale `scripts/play.py`, 210 righe)
Non è nel repo `unitree-r1-experiments` perché non lo abbiamo modificato: sta nel clone `~/workspace/unitree_rl_mjlab/scripts/`. Cartella `scripts/`: `train.py`, `play.py`,
`list_envs.py`, `visualize_terrain.py`, `csv_to_npz.py`.

Cosa fa: prende una policy addestrata, la fa girare **nell'ambiente di training** (mjlab) e apre un visualizzatore.
1. Carica la configurazione con `load_env_cfg(task_id, play=True)` e `load_rl_cfg(task_id)`.
2. Sceglie l'agente con `--agent`: `zero` (azioni nulle), `random`, `trained` (checkpoint `model_*.pt`, con `--checkpoint-file`).
3. Costruisce `--num-envs` ambienti (noi 1; il training ne aveva 2048).
4. Carica i pesi e ottiene la policy di inferenza (`runner.get_inference_policy`: solo l'actor).
5. Apre il visualizzatore `--viewer` (`native` = finestra MuJoCo; `viser` = browser; `auto` sceglie in base al display).
6. Ciclo: osservazioni → policy → azione → un passo di simulazione.

**Cosa non fa:** non addestra, **non è sim2sim** (stesso simulatore e stesso calcolo delle osservazioni del training), **non usa l'ONNX** (legge il `.pt`).
**Cosa cambia con `play=True`** (letto in `config/r1/env_cfgs.py`): episodio praticamente infinito, **niente rumore sulle osservazioni dell'actor**, **niente spinte** (`push_robot` rimosso),
niente curriculum, e per l'R1 piatto i comandi `wz` limitati a ±0,5. Quindi il training era più duro di ciò che si vede in `play.py`.

### 23.3 `agent.yaml` ed `env.yaml`
- Non sono scritti a mano né dall'agente: li genera **`scripts/train.py`** all'avvio, righe 135-136 (`dump_yaml(log_dir / "params" / "env.yaml", env_cfg)` e analogo per `agent.yaml`).
  Timestamp del run `lungo1`: 28/10 alle 09:49:08, pochi secondi dopo l'avvio.
- La copia nel repo (`unitree_rl_mjlab/policies/r1_velocity_lungo1/`) è **identica** all'originale (`cmp`).
- Sono una **registrazione**: nessuno script Python del repo li legge (ricerca su `*.py` escluso `.venv`; non verificato per librerie esterne). La configurazione reale vive in classi Python del clone e
  viene modificata dalle opzioni da riga di comando (`--env.scene.num-envs=2048`, `--agent.max-iterations=3000`, ecc.). Servono a sapere con quali parametri è stato addestrato un modello.
- Il controllore **non** li usa: legge solo i metadati incorporati nell'ONNX.

### 23.4 Aggiornamento della mappa
La voce "doc" della sezione 22 (portare nella guida PPO, `play.py`, `agent.yaml`) è **fatta** con questa sezione. Nuova regola di lavoro (2026-11-03): la guida si aggiorna automaticamente a ogni cosa
imparata, e il file di contesto `~/unitree-r1-experiments/AGENTS.md` raccoglie stato, regole e mappa per chi riparte da zero.
