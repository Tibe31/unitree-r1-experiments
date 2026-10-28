# unitree_rl_mjlab: addestramento della policy di camminata dell'R1

Questa cartella **non contiene file modificati** del repository ufficiale
[unitree_rl_mjlab](https://github.com/unitreerobotics/unitree_rl_mjlab): il clone usato e' rimasto intatto e tutto
si fa con i suoi script, passando opzioni da riga di comando. Qui ci sono invece le cose che servono a **ripetere la
prova**: le versioni che funzionano, i comandi, i parametri del training e la policy ottenuta.

| File | Cosa contiene |
|---|---|
| `requirements.txt` | le versioni essenziali dei pacchetti (quelle che contano per far partire il training) |
| `requirements-freeze.txt` | elenco completo dei 158 pacchetti dell'ambiente (`uv pip freeze`, senza il progetto locale) |
| `policies/r1_velocity_lungo1/policy.onnx` | la policy addestrata (845 KB), pronta per `r1_velocity_policy_controller.py` |
| `policies/r1_velocity_lungo1/agent.yaml` | configurazione di PPO e delle reti del run |
| `policies/r1_velocity_lungo1/env.yaml` | configurazione completa dell'ambiente del run |

## Versione del repository ufficiale

`unitree_rl_mjlab` al commit `1425b15` (13 aprile 2026, "Fix the warnings during rough-terrain training").

```bash
git clone https://github.com/unitreerobotics/unitree_rl_mjlab.git
git -C unitree_rl_mjlab checkout 1425b15
```

## Ambiente

Serve una GPU NVIDIA (provato su una RTX 5060 portatile, 8 GB, in WSL2 con Ubuntu) e **Python 3.11**
(`mjlab 1.2.0` richiede `>=3.10,<3.14`).

```bash
cd unitree_rl_mjlab
uv venv --python 3.11 .venv
source .venv/bin/activate
uv pip install torch --index-url https://download.pytorch.org/whl/cu128
uv pip install -e .
uv pip install "mujoco==3.5.0" "warp-lang==1.12.0" scipy
```

La build di PyTorch ottenuta con l'indice `cu128` riportava CUDA 13.0 (`2.14.1+cu130`) e funziona sulla GPU Blackwell.

### Le quattro correzioni necessarie

L'installazione "pulita" non parte. Questi sono i problemi incontrati e perche':

1. **`mujoco` troppo recente.** `pip install -e .` installa `mujoco 3.17.0`, che ha rimosso `mjENBL_MULTICCD`, ancora usato da
   `mujoco-warp 3.5.0` (errore: `AttributeError ... has no attribute 'mjENBL_MULTICCD'`). I requisiti dicono solo `mujoco>=3.5.0`.
   Soluzione: `mujoco==3.5.0`.
2. **Manca `scipy`.** `mjlab` lo importa (`terrains/heightfield_terrains.py`) senza dichiararlo. Soluzione: `uv pip install scipy`.
3. **`warp-lang` troppo recente.** Con `1.18.0` `mjlab` fallisce (`module 'warp' has no attribute 'context'`).
   Soluzione: `warp-lang==1.12.0`, il minimo richiesto da `mjlab`.
4. **Logger Weights & Biases incompatibile.** Il pacchetto `wandb` installato non va d'accordo con `rsl-rl`
   (`ValidationError ... start_method ... Extra inputs are not permitted`). Soluzione: usare TensorBoard con
   `--agent.logger=tensorboard`.

## Addestramento

```bash
python scripts/train.py Unitree-R1-Flat \
  --env.scene.num-envs=2048 \
  --agent.max-iterations=3000 \
  --agent.logger=tensorboard \
  --agent.run-name=lungo1
```

- Produce `logs/rsl_rl/r1_velocity/<data>_lungo1/` con un checkpoint `model_*.pt` ogni 100 iterazioni e, alla fine, `policy.onnx`.
- Durata: 1 h 51 min 52 s per 3000 iterazioni (circa 25.800 passi di simulazione al secondo).
- Risorse misurate: GPU circa 1,1-1,3 GB su 8; RAM di WSL circa 3,3 GB su 7,6.
- Il README ufficiale usa 4096 ambienti; qui 2048 per via degli 8 GB della GPU.
- Una corsa breve di 300 iterazioni (circa 9 minuti) basta solo a far stare in piedi il robot, non a farlo camminare.

Risultati a fine training (iterazione 2999): ricompensa media 37,4; durata degli episodi 995 passi; nessuna caduta;
`track_linear_velocity` 0,75; `foot_gait` 0,44. Il robot cammina in `play.py` e in `unitree_mujoco`.

## Visualizzare la policy

```bash
python scripts/play.py Unitree-R1-Flat --agent trained \
  --checkpoint-file logs/rsl_rl/r1_velocity/<data>_lungo1/model_2999.pt \
  --num-envs 1 --viewer native
```

`--viewer native` apre la finestra di MuJoCo; `viser` la apre nel browser; `auto` sceglie da sola. La finestra occupa
circa 4 GB di RAM: chiuderla a fine uso.

## La policy inclusa

`policies/r1_velocity_lungo1/policy.onnx`: ingresso `obs` `[1, 83]`, uscita `actions` `[1, 24]`. I metadati incorporati
(`joint_names`, `default_joint_pos`, `joint_stiffness`, `joint_damping`, `action_scale`, `observation_names`) sono la fonte
di verita' per il controllore. Le 83 osservazioni sono, in ordine: velocita' angolare (3), gravita' proiettata (3),
comando di velocita' (3), fase del passo (2), posizione relativa dei giunti (24), velocita' dei giunti (24), ultima azione (24).

**Attenzione: `deploy/robots/r1/config/policy/velocity/v0/params/deploy.yaml` del repository ufficiale ha una scala delle
azioni di 0.25 per tutti i giunti**, mentre in addestramento e' per giunto (`0.25 * effort / stiffness`, da 0.15 a 0.4125,
come nel metadato `action_scale`). Non usare quella del `deploy.yaml`.

Per eseguirla in `unitree_mujoco` vedi `../README.md` e `../unitree_sdk2_python/example/r1/low_level/r1_velocity_policy_controller.py`.

`sync.sh` non tocca questa cartella: copia solo i file modificati dei cloni `unitree_mujoco` e `unitree_sdk2_python`.
