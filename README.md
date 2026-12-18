# unitree-r1-experiments

Esperimenti di controllo del robot **Unitree R1** in simulazione (MuJoCo): esempi a basso livello per imparare
come funziona il ciclo controllore <-> robot e un controllore che fa **camminare** il robot con una policy di
reinforcement learning addestrata con [unitree_rl_mjlab](https://github.com/unitreerobotics/unitree_rl_mjlab).

Le cartelle `unitree_mujoco/` e `unitree_sdk2_python/` contengono **solo i file modificati o aggiunti** rispetto ai due
repository ufficiali di Unitree: vanno copiati sopra i cloni originali, nello stesso percorso. Il resto del repository
(guida, policy addestrata, progetti isolati in `demos/`) e' descritto qui sotto.

## Struttura del repository

| Percorso | Cosa contiene |
|---|---|
| `unitree_mujoco/`, `unitree_sdk2_python/` | **overlay** da copiare sopra i cloni ufficiali (esempi a basso livello e controllore della policy; sezioni seguenti) |
| `unitree_rl_mjlab/` | **non** e' un overlay: README, versioni dei pacchetti, policy addestrata `lungo1`, `agent.yaml`, `env.yaml` |
| `docs/guida_unitree_r1_rl.md` | guida cronologica principale (comandi, errori, concetti; distingue verificato / non verificato) |
| `demos/greet_unitree_mujoco/` | progetto isolato **«saluta la persona»**: camera simulata + YOLO + saluto, simulazione con DDS |
| `demos/stand_wave_mujoco/` | progetto isolato **«equilibrio mentre saluta»**: policy `lungo1` a terra + saluto del braccio destro; prove di spinta, robustezza a ritardo/massa/guadagni, livello di sicurezza; la sua guida contiene anche il piano del training robusto (sezioni 7-9), **non ancora implementato** |
| `AGENTS.md` | contesto del progetto per chi riparte da zero (utente, regole di lavoro, stato) |
| `sync.sh` | copia nel repo i file modificati dei cloni in `~/workspace` (`-n` = anteprima) |

Ogni progetto in `demos/` e' **isolato**: ha README, AGENTS.md e guida propri e un proprio ambiente Python; non mescolarli.
Il simulatore e il controllore parlano solo via DDS, come con il robot vero.

Chi lavora nel workspace (`~/workspace`, dove stanno i cloni e il virtualenv) aggiorna questo repository con
`./sync.sh`, che copia qui dentro i file modificati o nuovi trovati in `~/workspace`; poi si fa il commit. Git non puo' tracciare file
dentro un altro repository annidato, per questo il repo e' separato dal workspace.

## Come ricreare l'ambiente

I file sono stati scritti e provati su queste versioni:

| repository | commit |
|---|---|
| [unitree_mujoco](https://github.com/unitreerobotics/unitree_mujoco) | `1eb6642e3f3fdfb7fb13a9794fd6a2dd93ea0e7d` |
| [unitree_sdk2_python](https://github.com/unitreerobotics/unitree_sdk2_python) | `814556d15970dd2ecf1c9984e845ca02ab07e206` |

```bash
mkdir workspace && cd workspace
git clone https://github.com/unitreerobotics/unitree_mujoco.git
git clone https://github.com/unitreerobotics/unitree_sdk2_python.git
git -C unitree_mujoco checkout 1eb6642e3f3fdfb7fb13a9794fd6a2dd93ea0e7d
git -C unitree_sdk2_python checkout 814556d15970dd2ecf1c9984e845ca02ab07e206

# poi, da una copia di questo repository, sovrascrivi i file
cp -r path/to/unitree-r1-experiments/unitree_mujoco/.        unitree_mujoco/
cp -r path/to/unitree-r1-experiments/unitree_sdk2_python/.   unitree_sdk2_python/

# ambiente Python (esempio)
cd unitree_sdk2_python && python3 -m venv .venv && source .venv/bin/activate
pip install -e . mujoco pygame numpy
```

## Come lanciare

Servono due terminali, entrambi con il virtualenv attivo.

```bash
# 1) il robot virtuale
cd unitree_mujoco/simulate_python
python unitree_mujoco.py

# 2) il controllore (uno a scelta)
cd unitree_sdk2_python/example/r1/low_level
python r1_low_level_example.py   # posa zero + oscillazione caviglie e polsi
python r1_arm_example.py         # braccio destro: alzata laterale + gomito
python r1_leg_example.py         # gambe: coscia in avanti + ginocchio, a fasi alterne
```

Dominio DDS `1` e interfaccia `lo`, come in `config.py`. L'avviso
`selected interface "lo" is not multicast-capable` e' innocuo.

## Far camminare l'R1 con una policy addestrata

`r1_velocity_policy_controller.py` esegue un `policy.onnx` addestrato sul task `Unitree-R1-Flat` di
`unitree_rl_mjlab` (inseguimento di velocita' su terreno piano). **Una policy gia' addestrata e' inclusa** in
`unitree_rl_mjlab/policies/r1_velocity_lungo1/policy.onnx`; per rifare l'addestramento (circa 2 ore su una RTX 5060
portatile con 8 GB) vedi [unitree_rl_mjlab/README.md](unitree_rl_mjlab/README.md), che spiega anche le versioni dei
pacchetti e le correzioni necessarie.

```bash
# 1) (facoltativo) addestramento, ambiente di unitree_rl_mjlab, Python 3.11
python scripts/train.py Unitree-R1-Flat --env.scene.num-envs=2048 \
  --agent.max-iterations=3000 --agent.logger=tensorboard
# produce logs/rsl_rl/r1_velocity/<data>/policy.onnx (e un checkpoint model_*.pt ogni 100 iterazioni)

# 2) nell'ambiente di unitree_sdk2_python serve onnxruntime
pip install onnxruntime

# 3) simulatore in un terminale, controllore in un altro
cd unitree_sdk2_python/example/r1/low_level
POL=percorso/di/unitree-r1-experiments/unitree_rl_mjlab/policies/r1_velocity_lungo1/policy.onnx
python r1_velocity_policy_controller.py $POL --dry-run   # la rete gira ma non comanda i motori
python r1_velocity_policy_controller.py $POL --vx 0.3    # il robot cammina
```

Il robot parte appeso alla elastic band: per camminare a terra spegnila con il tasto `9` nella finestra di MuJoCo
(`7` e `8` la accorciano e la allungano). `--vx`, `--vy`, `--wz` fissano il comando di velocita' (limiti
−0.5..1.0 m/s, −0.5..0.5 m/s, −1..1 rad/s).

## Cosa e' stato cambiato rispetto all'originale

### `unitree_mujoco/simulate_python/`
- **`config.py`**: `ROBOT = "r1"`, `USE_JOYSTICK = 0`, `ENABLE_ELASTIC_BAND = True`.
- **`unitree_sdk2py_bridge.py`**
  - `SetupJoystick` non chiama piu' `sys.exit()`. Se non c'e' un gamepad, quella chiamata, eseguita nel thread
    di simulazione, lo terminava in silenzio: il viewer restava aperto ma `mj_step` non girava mai e il
    robot restava congelato.
  - Mapping dei giunti **per nome** (`R1_JOINT_TO_IDL`) e indirizzi `qpos`/`qvel` letti dal modello. L'ordine
    di `qpos` segue l'albero dei corpi, non quello degli attuatori: assumere `qpos[7 + i]` e' sbagliato per
    gli indici >= 14.
  - Il `LowState` include ora IMU (quaternione, giroscopio, accelerometro, rpy) e `tau_est`.
- **`unitree_mujoco.py`**: la elastic band usa il body `pelvis` per l'R1, con punto di ancoraggio e
  rigidezza tarati sul robot. In piu' applica la coppia `r x F` che fa passare la retta d'azione della band per
  il baricentro del robot, cosi' non ruota come un pendolo. Un PD sull'assetto del bacino era instabile:
  il bacino ha inerzia minuscola e con `dt = 5 ms` diverge.

### `unitree_sdk2_python/example/r1/low_level/`
- **`r1_low_level_example.py`**: tre fasi da 3 s (rampa alla posa zero, caviglie in modo PR, caviglie e polsi in
  modo AB), con gain su tutti i giunti.
- **`r1_arm_example.py`** *(nuovo)*: esempio minimale per imparare a muovere un braccio.
- **`r1_leg_example.py`** *(nuovo)*: coscia e ginocchio che salgono e scendono, alternati tra le due gambe;
  fa oscillare il polso sinistro.
- **`r1_velocity_policy_controller.py`** *(nuovo)*: controllore che esegue la policy ONNX. Costruisce le 83
  osservazioni dal `LowState` (velocita' angolare, gravita' proiettata, comando, fase del passo, posizione e velocita'
  dei giunti, ultima azione), calcola `posa_default + azione * scala` e ripubblica il comando ogni 5 ms (la policy
  gira a 50 Hz). Ordine dei giunti, posa di default, guadagni PD e **scala delle azioni per giunto** sono letti dai
  metadati dell'ONNX: il `deploy.yaml` del repo di addestramento ha invece 0.25 per tutti i giunti, che non
  corrisponde all'addestramento (la scala vera e' `0.25 * effort / stiffness`, da 0.15 a 0.4125). I 5 giunti che la
  policy non conosce vengono tenuti a 0. Se il busto si inclina di oltre 1 rad smorza i motori.

## Limiti noti

- Il modello MJCF ha 29 attuatori ma solo 24 corrispondono a motori dell'R1 reale; gli indici 14, 20, 21, 27 e
  28 sono giunti fittizi. La testa (indici IDL 29-30) non esiste nel modello.
- Il bridge tratta le caviglie A/B come giunti seriali pitch/roll: e' un'approssimazione del meccanismo
  parallelo reale.
- Gli esempi a basso livello non hanno un controllore di equilibrio: restano sospesi alla band: senza di essa cadrebbero.
  Con la policy il robot cammina a terra senza band (provato in simulazione, a vista, con `--vx 0.3`).
- Per la camminata non e' stata misurata la velocita' reale ne' sono stati provati sistematicamente altri comandi, il
  comando nullo o le spinte. Il PD del bridge calcola la coppia solo quando arriva un `LowCmd`: il controllore deve
  quindi ripubblicare ogni passo fisico (5 ms).
- Nessuna prova sul robot reale.

## Licenza

Vedi [LICENSE-UPSTREAM.md](LICENSE-UPSTREAM.md).
