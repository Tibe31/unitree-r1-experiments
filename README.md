# unitree-r1-experiments

Esperimenti di controllo a basso livello del robot **Unitree R1** in simulazione (MuJoCo), con esempi
guidati per imparare come funziona il ciclo controllore <-> robot.

Questo repository contiene **solo i file modificati o aggiunti** rispetto ai due repository ufficiali di Unitree.
Vanno copiati sopra i cloni originali, nello stesso percorso.

Chi lavora nel workspace (`~/workspace`, dove stanno i cloni e il virtualenv) aggiorna questo repository con
`./sync.sh`, che copia i sei file da `~/workspace` qui dentro; poi si fa il commit. Git non puo' tracciare file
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
- **`r1_leg_example.py`** *(nuovo)*: coscia e ginocchio che salgono e scendono, alternati tra le due gambe.

## Limiti noti

- Il modello MJCF ha 29 attuatori ma solo 24 corrispondono a motori dell'R1 reale; gli indici 14, 20, 21, 27 e
  28 sono giunti fittizi. La testa (indici IDL 29-30) non esiste nel modello.
- Il bridge tratta le caviglie A/B come giunti seriali pitch/roll: e' un'approssimazione del meccanismo
  parallelo reale.
- Il robot e' sospeso dalla band: non c'e' un controllore di equilibrio, quindi senza band cade.

## Licenza

Vedi [LICENSE-UPSTREAM.md](LICENSE-UPSTREAM.md).
