# AGENTS.md — contesto del progetto "Unitree R1 in simulazione / physical AI"

> **Per chi legge (un agente o un LLM che riparte da zero):** questo file ti dice chi è l'utente, qual è l'obiettivo, come lavorare con lui,
> cosa è stato fatto e verificato, cosa è ancora aperto e dove sta ogni cosa. Leggilo tutto prima di agire. La cronaca dettagliata
> (comandi, errori, output) è in `~/unitree-r1-experiments/docs/guida_unitree_r1_rl.md`; questo file ne è l'indice operativo.
> **Ultimo aggiornamento:** 2026-12-18. Aggiornalo quando cambia lo stato (vedi "Regole di lavoro").

---

## 1. Chi è l'utente e qual è l'obiettivo

- Parla **italiano**. Sta **imparando** la physical AI (robot + reinforcement learning). Dice esplicitamente: *"non devi mai dare nulla per scontato, sto
  facendo tutto questo per imparare"*. Vuole capire ogni passo, non solo vederlo funzionare.
- Obiettivo concreto: far camminare l'**Unitree R1** (umanoide) **in simulazione**, capendo come funziona (task, ricompense, PPO, ONNX, sim2sim), e poi
  proseguire con esperimenti (altri comandi, applauso/motion imitation, ecc.).
- Usa la guida `~/unitree-r1-experiments/docs/guida_unitree_r1_rl.md` come materiale da dare a un altro LLM che scriverà un tutorial. Per questo conta che tutto sia riportato
  con i comandi esatti e con la distinzione **verificato / non verificato**.
- Nessuna prova sul robot reale finora. **Dal 2026-11-19 un cliente ha ordinato un R1 EDU** e l'utente deve consigliarlo sugli accessori (guida 29): la voce C4 (rischi sul robot reale) diventa rilevante.

## 2. Regole di lavoro (preferenze dell'utente, da rispettare)

1. **Spiega prima di agire** quando lo chiede ("rispiegamelo prima di fare qualsiasi cosa"). Non dare nulla per scontato: definisci i termini.
2. **Aggiorna la guida automaticamente** con ciò che si impara (regola data il 2026-11-03): dopo ogni spiegazione concettuale, lettura di codice, esperimento
   o errore risolto, aggiungi/aggiorna `~/unitree-r1-experiments/docs/guida_unitree_r1_rl.md` **senza aspettare che l'utente lo chieda**, e dillo nel messaggio finale.
   Aggiorna anche la sezione 12 di questo file (stato) e la mappa dei passi quando cambia qualcosa.
3. **Distingui sempre verificato / non verificato.** Non presentare ipotesi come fatti. Quando una cosa è un'inferenza dal codice o dalla letteratura, scrivilo.
   Se hai sbagliato, correggilo apertamente (anche nella guida).
4. **Lanciamo prima io, poi lui** per i test visivi ("lancialo prima tu poi lo lancio io"): per i test con finestra (MuJoCo) di solito è l'utente a guardare.
5. **Commit solo su richiesta.** I **push li fa l'utente** (`! cd ~/unitree-r1-experiments && git push`, con il suo token come password): l'agente non ha credenziali GitHub.
   Messaggi di commit in italiano, chiusi con la riga di attribuzione richiesta dall'ambiente (es. `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`).
6. **Non rilanciare da solo** comandi in background fermati per poca memoria. Riferisci cosa è stato fermato e perché; riavvia solo se richiesto.
7. Prima di sovrascrivere o cancellare qualcosa, guarda il bersaglio. Per azioni verso l'esterno (push, pubblicazioni) chiedi conferma.
8. Risposte in italiano, chiare e strutturate (tabelle ok), senza riassumere cose già dette.

## 3. Ambiente di lavoro

- **Windows 11 + WSL2 (Ubuntu)**, utente WSL `andrea`, home `/home/andrea`. L'agente gira su Windows con Git Bash/PowerShell e raggiunge WSL con
  `wsl.exe -d Ubuntu -- bash -s <<'EOF' ... EOF`.
  - Dentro quel pattern usa **heredoc con apice** (`<<'EOF'`) e **non** `bash -c '...$VAR...'`: la shell esterna espande le variabili e il comando si rompe.
  - Gli heredoc **annidati** hanno dato problemi: per testi lunghi usa lo strumento Write su un file nello scratchpad e poi `tr -d '\r' >> destinazione`.
  - `uv` è in `~/.local/bin/uv` (non nel PATH delle shell non interattive).
- **Terminazioni di riga:** nei file Linux tieni **LF**. Un `sync.sh` con CRLF non funziona (`set: pipefail: invalid option name`). Il repo ha `.gitattributes`
  (`*.sh`, `*.py` → LF). Dopo ogni modifica alla guida verifica che i CR siano 0 (`tr -cd '\r' < file | wc -c`).
- **Hardware:** RAM fisica 15,6 GB, **limite WSL 7,6 GB**; GPU NVIDIA RTX 5060 portatile (8 GB, architettura Blackwell). `play.py` da solo occupa circa 4 GB di RAM:
  chiuderlo a fine uso. Più comandi in background sono stati terminati dal sistema per poca memoria.
- Altre trappole già incontrate: `pgrep -f "..."` in un loop può trovare **sé stesso** e non finire mai; con Python in pipe/log usa `python -u` (stdout bufferizzato).

## 4. Mappa dei file e dei repository

| Cosa | Dove |
|---|---|
| **Guida cronologica** (sezioni 0–24, oltre 1100 righe) | `~/unitree-r1-experiments/docs/guida_unitree_r1_rl.md` (sotto git) |
| **Questo file** | `~/unitree-r1-experiments/AGENTS.md` |
| Repo personale (privato, GitHub `unitree-r1-experiments`) | `~/unitree-r1-experiments` |
| Workspace con i cloni ufficiali | `~/workspace/{unitree_mujoco, unitree_sdk2_python, unitree_rl_mjlab}` |
| Controllore della policy (nostro) | `~/workspace/unitree_sdk2_python/example/r1/low_level/r1_velocity_policy_controller.py` |
| Policy addestrata | `~/unitree-r1-experiments/unitree_rl_mjlab/policies/r1_velocity_lungo1/policy.onnx` (845 KB) |
| **Progetto isolato «saluta la persona»** (camera simulata + YOLO + saluto, simulazione con DDS) | `~/unitree-r1-experiments/demos/greet_unitree_mujoco/`: ha **README.md, AGENTS.md e guida propri** (`docs/guida.md`); non mescolarlo con questo file |
| **Progetto isolato «equilibrio mentre saluta»** (R1 a terra, policy `lungo1` + saluto sul braccio destro, solo simulazione) | `~/unitree-r1-experiments/demos/stand_wave_mujoco/` (README, AGENTS e guida propri). Esito: con osservazioni vere cade 10/10; nascondendo alla policy le osservazioni del braccio destro resta in piedi 10/10. Robustezza (2026-12-11): regge ritardo ≤40 ms, +2 kg, massa ×0,9–1,2, guadagni ×0,7–1,15 uno alla volta; insieme cade. |
| Run di training originale | `~/workspace/unitree_rl_mjlab/logs/rsl_rl/r1_velocity/2026-10-28_09-49-03_lungo1/` (`model_0…2999.pt`, `policy.onnx`, `params/`) |
| Sincronizza cloni → repo | `~/unitree-r1-experiments/sync.sh` (solo `unitree_mujoco` e `unitree_sdk2_python`; **non** tocca `unitree_rl_mjlab/`) |

**Repo `unitree-r1-experiments`** contiene solo i **file modificati o aggiunti** rispetto ai due repo ufficiali (da copiare sopra i cloni), più la cartella
`unitree_rl_mjlab/` (README, `requirements.txt`, `requirements-freeze.txt`, policy, `agent.yaml`, `env.yaml`: *non* è un overlay).
Stato alla data di questo file: `main` allineato a `origin/main` (ultimo commit `0889328`). Commit principali: `8b7792b` (fix bridge e band), `d071305` (sync.sh),
`eb1f9a8` (.gitattributes), `1eee956` (leg example), `270d300` (controllore + README), `0889328` (cartella mjlab).

Versioni dei cloni usati: `unitree_mujoco` `1eb6642e3f3fdfb7fb13a9794fd6a2dd93ea0e7d`, `unitree_sdk2_python` `814556d15970dd2ecf1c9984e845ca02ab07e206`,
`unitree_rl_mjlab` `1425b15` (non modificato).

**Tre ambienti Python separati:**
- `~/workspace/unitree_rl_mjlab/.venv` — training (Python 3.11, mjlab 1.2.0, `mujoco==3.5.0`, `warp-lang==1.12.0`, torch 2.14.1 con GPU, rsl-rl-lib 5.0.1, scipy).
- `~/workspace/unitree_sdk2_python/.venv` — simulatore e controllore (`mujoco 3.16.0`, `onnxruntime`, `unitree_sdk2py`).
- Il progetto isolato `demos/greet_unitree_mujoco` ha ora un **proprio `.venv`** (vedi il suo AGENTS.md); il vecchio `~/workspace/greet_venv` è stato eliminato il 2026-12-02.

## 5. Cosa è stato fatto (in ordine)

1. Capite le due strade (robot reale con `LocoClient` / simulazione con policy). Non esiste una policy pre-addestrata per R1.
2. Confronto `unitree_rl_gym` (Isaac Gym, quasi fermo, **senza R1**) contro `unitree_rl_mjlab` (mjlab + mujoco-warp su GPU, attivo, **supporta R1**) → scelto mjlab.
3. Controllo macchina, clone, installazione con **4 correzioni di versione** (vedi sezione 9), test di fumo (3 iter), corsa breve (300 iter: il robot sta solo in piedi).
4. **Training lungo** `lungo1`: 3000 iterazioni, 2048 ambienti, 1 h 51 min 52 s. Risultati: reward medio 37,4, episodi ~995 passi, nessuna caduta,
   `track_linear_velocity` 0,75, `foot_gait` 0,44, std dell'azione 0,37.
5. Verifica con `play.py`: **il robot cammina**.
6. Pulizia del repo (CRLF, `.gitattributes`, commit del leg example).
7. **Sim2sim**: letto il codice di deploy, scritto `r1_velocity_policy_controller.py`, provato con `--dry-run`, appeso alla band e poi **a terra**: **il robot cammina
   in `unitree_mujoco` con `--vx 0.3`** (log di 57 s senza cadute, gambe alternate, passettini).
8. Salvato il lavoro nel repo (controllore, README, cartella `unitree_rl_mjlab/` con policy e ricetta).
9. Sessioni concettuali (nessun comando): cosa c'è nell'ONNX, VLA, motion imitation da CSV, tassonomia RL/IL/ibridi, PPO, `play.py`, `agent.yaml` (guida sezione 20).
10. **A1** letta la struttura delle ricompense di `Unitree-R1-Flat` (guida sezione 21) e creata la mappa dei prossimi passi (guida sezione 22).

## 6. Concetti chiave (riassunto; i dettagli sono nella guida)

- **Task** = scena + osservazioni + azioni + ricompense (+ comandi, terminazioni, eventi). Nome usato: **`Unitree-R1-Flat`** (velocità su terreno piano).
- **RL** (ricompensa, PPO via `rsl-rl`) contro **IL** (dimostrazioni). **Motion imitation non è una terza famiglia**: è RL con ricompensa costruita da un movimento di riferimento
  (DeepMimic). **VLA** = modello immagini + linguaggio → azioni, di solito per IL, a frequenza bassa, **sopra** una policy di basso livello come la nostra.
- **Policy** = MLP 512-256-128, ELU, **83 osservazioni → 24 azioni**, dt fisico 0,005 s, decimation 4 → **50 Hz**. Nell'ONNX c'è solo l'actor (il critic è scartato).
- **Osservazioni (83), in ordine:** `base_ang_vel`(3), `projected_gravity`(3), `command` vx/vy/wz (3), `phase` sin/cos (2; periodo 0,6 s, zero se `|cmd|<0,1`),
  `joint_pos − default`(24), `joint_vel`(24), `last_action`(24).
- **Azione → target:** `q_target = default + azione × scala_giunto`, con scala `0,25·effort/stiffness` per giunto: 0,15 anche/ginocchia/vita; 0,3125 caviglie; 0,375 spalla pitch/roll;
  0,4125 spalla yaw/gomito/polso. **Il `deploy.yaml` ufficiale ha 0,25 per tutti: è sbagliato rispetto al training.** La fonte di verità sono i **metadati dell'ONNX**
  (`joint_names`, `default_joint_pos`, `joint_stiffness`, `joint_damping`, `action_scale`, `observation_names`, `command_names`, `run_path`).
- **24 giunti ↔ indici `LowCmd` `[0..13, 15..19, 22..26]`**; il modello di `unitree_mujoco` ha 29 attuatori e gli indici extra **14, 20, 21, 27, 28** vengono tenuti fermi dal controllore
  (`EXTRA_JOINTS`). La testa non esiste nel modello.
- **Bridge:** `tau = tau_ff + kp(q_cmd−q) + kd(dq_cmd−dq)`, calcolata **solo quando arriva un `LowCmd`** → il controllore deve **ripubblicare ogni 5 ms**. DDS **dominio 1**, interfaccia `lo`.
  Elastic band: tasti nella finestra MuJoCo `7` accorcia, `8` allunga, `9` attiva/disattiva.
- **Controllore** (`r1_velocity_policy_controller.py`): fase di alzata (smoothstep verso la posa di default, `--stand-time` 3 s), poi policy a 50 Hz; se il busto si inclina oltre 1 rad
  smorza tutti i motori (`kp=0, kd=3`). Limiti comando: `vx −0,5..1,0`, `vy −0,5..0,5`, `wz −1..1`. Opzioni: `--vx --vy --wz --stand-time --dry-run`.
- **Ricompense (sezione 21):** 17 termini; `foot_gait` è un "metronomo" a 0,6 s; `pose` tiene le braccia vicine al default; `is_terminated = −200`.
  Il curriculum dei comandi passa alla seconda fase solo dopo 120.000 passi: il nostro training ne ha fatti 72.000 (**se** il contatore conta un passo per `env.step`: non verificato).
- **PPO:** rollout di 24 passi × 2048 ambienti = 49.152 campioni per iterazione; 5 epoche, 4 mini-batch; `clip_param` 0,2; `gamma` 0,99; `lam` 0,95; LR adattivo (`desired_kl` 0,01).
  `agent.yaml`/`env.yaml` sono una **registrazione** scritta da `scripts/train.py` all'avvio (righe 135-136); nessuno script del repo li legge.
- **`play.py`** (clone ufficiale `scripts/play.py`): fa vedere una policy nell'ambiente di training (mjlab), legge il checkpoint `.pt` (non l'ONNX), non è sim2sim. In `play` sono tolti
  rumore e spinte, quindi il training era più duro di ciò che si vede.

- **Struttura di un task mjlab (guida 24).** Un task è una *ricetta* (config) letta dal motore generico di mjlab. Due parti: **A. mondo fisico** = scena (terreno + entità `robot` + sensori, in `num_envs`
  ambienti paralleli; costruita da mjlab con i dati del repo) + simulazione (`timestep 0,005`, `decimation 4` → 50 Hz, episodio 20 s); **B. regole del gioco** = 8 manager (osservazioni, azioni, comandi,
  eventi, ricompense, terminazioni, curriculum, metriche), ognuno un dizionario `nome → termine`. I manager non si chiamano tra loro: li chiama `ManagerBasedRlEnv` in ordine fisso e comunicano tramite
  scena e comando corrente. Tre strati di configurazione: mjlab → `velocity_env_cfg.py` (comune) → `r1/env_cfgs.py` (R1), registrati in `r1/__init__.py`. Tre momenti: import, costruzione, ciclo.

## 7. Comandi essenziali

```bash
# Training (ambiente unitree_rl_mjlab, ~1h52 su RTX 5060)
cd ~/workspace/unitree_rl_mjlab && source .venv/bin/activate
python scripts/train.py Unitree-R1-Flat --env.scene.num-envs=2048 --agent.max-iterations=3000 \
  --agent.logger=tensorboard --agent.run-name=lungo1

# Vedere la policy in mjlab (usa ~4 GB di RAM: chiudere dopo)
python scripts/play.py Unitree-R1-Flat --agent trained \
  --checkpoint-file logs/rsl_rl/r1_velocity/<data>_lungo1/model_2999.pt --num-envs 1 --viewer native

# Sim2sim: due terminali, ambiente di unitree_sdk2_python
cd ~/workspace/unitree_mujoco/simulate_python && source ~/workspace/unitree_sdk2_python/.venv/bin/activate && python unitree_mujoco.py
cd ~/workspace/unitree_sdk2_python/example/r1/low_level && python -u r1_velocity_policy_controller.py \
  ~/unitree-r1-experiments/unitree_rl_mjlab/policies/r1_velocity_lungo1/policy.onnx --vx 0.3      # (--dry-run per non muovere i motori)
# Nella finestra MuJoCo: tasto 9 spegne la band per camminare a terra.

# Salvare il lavoro
cd ~/unitree-r1-experiments && ./sync.sh -n    # anteprima; senza -n copia i file modificati dei cloni
```

## 8. Verificato / non verificato

**Verificato (provato nella sessione):** la normalizzazione delle osservazioni è **dentro l'ONNX** (nodi `Sub`/`Div`, guida 25: al controllore vanno le osservazioni grezze; `projected_gravity` ha divisore ~0,06, quindi è molto sensibile agli errori di IMU); ambiente funzionante su GPU Blackwell; training completo; il robot cammina in `play.py`; il controllore passa `--dry-run`, regge appeso e **cammina
a terra in `unitree_mujoco` con `--vx 0.3`** (57 s senza cadute); il mapping dei giunti; il segno di `ProjectedGravity` (confermato con scipy); gli indici dei giunti extra.

**Non verificato / aperto:**
- valori numerici delle prove B2 diverse da `--vx 0.3` (l'utente dice che tornano, senza numeri) e ripetibilità tra prove; il tempo reale del simulatore (stimato ~87% dalla prima misura, non misurato direttamente);
- se i passi sono più corti che in `play.py` (ipotesi: nessun termine premia la lunghezza del passo);
- comportamento con altri comandi (`--vx 0.6`, negativi, `--vy`, `--wz`, comando zero) e con le spinte;
- equivalenza fisica tra `r1.xml` (mjlab) e `R1_C++.xml` (`unitree_mujoco`); posizione dell'IMU nel modello di training;
- se `common_step_counter` conta un passo per `env.step` (determina se la seconda fase del curriculum è stata raggiunta);
- se i task Tracking esistono anche per R1 (risultano solo per G1) e cosa fa `scripts/csv_to_npz.py`;
- nessuna prova sul robot reale.

## 9. Errori incontrati e soluzioni (per non ripeterli)

| Sintomo | Causa | Soluzione |
|---|---|---|
| `AttributeError ... mjENBL_MULTICCD` | `pip` installa `mujoco 3.17`, che rimuove quella costante | `uv pip install "mujoco==3.5.0"` |
| `ModuleNotFoundError: scipy` | dipendenza non dichiarata da mjlab | `uv pip install scipy` |
| `module 'warp' has no attribute 'context'` | `warp-lang 1.18` troppo recente | `uv pip install "warp-lang==1.12.0"` |
| wandb `start_method ... Extra inputs are not permitted` | wandb incompatibile con rsl-rl | `--agent.logger=tensorboard` |
| Robot fermo dopo 300 iterazioni | addestramento troppo corto | corsa lunga da 3000 iterazioni |
| Robot congelato nel simulatore | `SetupJoystick` chiamava `sys.exit()` nel thread di simulazione senza gamepad | modificato in `unitree_sdk2py_bridge.py` (nel repo) |
| Log del controllore vuoto | stdout bufferizzato | `python -u` |
| `set: pipefail: invalid option name` | `sync.sh` con CRLF | LF + `.gitattributes` |
| Loop di attesa mai terminato | `pgrep -f` trova sé stesso | rilevare la fine dal log/file, non da `pgrep -f` |
| Comando in background fermato | poca RAM (con `play.py` aperto) | chiudere `play.py`; non rilanciare da soli |
| Lettura sbagliata di `error_vel_xy` | indicatore debole (0,03 già a iter 0) | usare `track_linear_velocity` e `foot_gait` |

## 10. Come aggiornare la documentazione

- **Guida `~/unitree-r1-experiments/docs/guida_unitree_r1_rl.md`:** numerazione 0–24. Sezione 18 = mappa dei passi, 19 = glossario, 20 = domande concettuali (seconda parte), 21 = lettura ricompense,
  22 = mappa dei prossimi passi, 23 = PPO, `play.py`, `agent.yaml`, 24 = come è organizzato un task mjlab (scena, simulazione, manager, tre momenti). Il glossario resta prima della 20; aggiungi le nuove sezioni **in fondo** con numero successivo e aggiungi i termini nuovi come righe del glossario.
  Procedura: scrivi il testo con lo strumento Write nello scratchpad, poi `tr -d '\r' < scratch >> guida`, per modifiche mirate usa uno script Python (`newline='\n'`).
  Controlla sempre `0` CR e il numero di righe.
- **Questo file:** aggiorna la sezione 11–12 (prossimi passi/stato) e la data in cima quando cambia qualcosa; ricorda di non scrivere mai token, password o email.
- **Repo:** committa solo su richiesta; se cambi file nei cloni esegui `./sync.sh -n` e poi `./sync.sh`.

## 11. Mappa dei prossimi passi (come nella sezione 22 della guida)

| ID | Tema | Stato |
|---|---|---|
| A1 | Leggere le ricompense di `Unitree-R1-Flat` | **fatto** (guida 21) |
| A2 | Aprire l'ONNX: normalizzazione incorporata? | **fatto** (guida 25): sì, `Sub`+`Div` come primi nodi |
| A3 | Randomizzazione del dominio, eventi, rumore delle osservazioni (approfondimento dei manager Eventi e Osservazioni) | **fatto** (guida 27): rumore sull'actor, 6 eventi; massa, PD e ritardi NON randomizzati |
| A4 | Struttura di un task mjlab (prerequisito del task custom) | **fatto** a livello alto (guida 24); restano l'interno dei manager e i task Tracking |
| B1 | Altri comandi di velocità (zero, `--vx 0.6`, `--vx -0.3`, `--wz 0.5`, `--vy 0.3`), restando nei limiti del curriculum | **chiuso dall'utente il 2026-11-10** ("test superati"): registrati `--vx 0.3` e `--vx 0.7` (guida 26.6, 26.9); gli altri provati senza numeri |
| B2 | Misurare la velocità reale (posizione del bacino da MuJoCo) | **fatto** (guida 26.6): `--vx 0.3` → media 0,290 m/s misurata e registrata; le altre prove sono state eseguite dall'utente, che riferisce "tutto torna", ma **i valori non sono registrati** |
| B3 | Spinte e robustezza | da fare |
| B6 | Sensibilità al ritardo (`--action-delay N`, guida 31) | **fatta in parte**: N=0 e 1 camminano, N=2, 3 e 6 cadono (una prova per valore); mancano misure con `r1_measure_velocity.py` e ripetizioni |
| B7 | Progetto isolato «saluta la persona» (camera simulata + YOLO + saluto, DDS) | **spostato** in `demos/greet_unitree_mujoco/` (ha un AGENTS.md proprio); fatto in simulazione, i dettagli sono lì |
| B4 | Applauso ibrido (policy a comando zero + braccia da CSV) | da fare |
| B5 | Confronto `r1.xml` e `R1_C++.xml` | da fare |
| C1 | Task custom di motion imitation (applauso) — `scripts/csv_to_npz.py` esiste, task Tracking del G1 da leggere | da fare |
| C2 | Terreni irregolari / gradini (task rough) | da fare |
| C3 | Livello alto sopra la camminata (verso i VLA) | idea |
| C4 | Robot reale: analisi dei rischi e preparazione | **ora rilevante** (guida 30): il cliente proverà policy come la nostra sul suo R1 EDU; il controllore ha dominio `1`/`lo` fisso, non gestisce `mode_machine`, e il training non copre ritardi/massa/PD |
| C5 | Più seed e training più lunghi | idea |
| doc | Portare nella guida le spiegazioni su PPO, `play.py`, `agent.yaml` | **fatto** (guida 23) |

## 12. Stato attuale (aggiornare)

- **Data:** 2026-12-02. Repo `main` allineato a `origin/main` (`0889328`). Nessuna modifica locale non committata nota all'ultima verifica (prima di creare questo file).
- **Handoff per ripartire da zero:** `docs/handoff_2026-12-18.md` (riassunto della sessione, decisioni, errori, dove riprendere). Leggilo per primo.
- **Aggiornamento 2026-12-18:** `main` allineato a `origin/main` (`1961a1e`). Dal 2026-12-02 il lavoro attivo è `demos/stand_wave_mujoco/` (robustezza a spinte, ritardo, massa, guadagni; strato di sicurezza; guida con architetture e **piano del training robusto «Unitree-R1-Flat-Robust»**, sezioni 7-9, solo piano: nessun codice di training scritto). Per lo stato aggiornato e i prossimi passi leggi **`demos/stand_wave_mujoco/AGENTS.md`**: le righe «Stato attuale» qui sotto sono ferme al 2026-12-02.
- Guida: sezioni 0–33, 0 CR (la 23 contiene PPO, `play.py`, `agent.yaml`; la 24 la struttura di un task mjlab; la 25 l'esito di A2; la 26 lo script e il protocollo di B2 e le misure a 0,3 e 0,7; la 27 l'esito di A3; la 28 la panoramica su NVIDIA GR00T e i VLA; la 29 la ricerca sugli accessori da ordinare con un R1 EDU; la 30 le lacune prima di provare la policy sul robot reale; la 31 la sensibilità al ritardo con `--action-delay`; la 32 camera, calcolo a bordo e applicazioni da proporre al cliente; la 33 è solo un puntatore al progetto isolato «saluta la persona»). La guida è in `docs/` e quindi sotto git (spostata il 2026-11-03).
- Ultimo lavoro (2026-12-02): ricerca su camera/Jetson/applicazioni per il cliente (guida 32); la demo «saluta la persona» (camera simulata, YOLO, DDS) è stata **spostata nel progetto isolato `demos/greet_unitree_mujoco/`** con README, AGENTS e guida propri (le sezioni 33-34 della guida sono state portate lì; resta il puntatore 33). Prima (2026-11-26): test di sensibilità al ritardo (guida 31). Aggiunta l'opzione `--action-delay N` a `r1_velocity_policy_controller.py` (azioni applicate con N passi da 20 ms di ritardo; `last_action` resta quella calcolata). Con `--vx 0.3`: N=0 cammina (33 s), N=1 cammina (13 s), **N=2 (40 ms), N=3 e N=6 cadono entro 2-4 s**: soglia tra 20 e 40 ms aggiunti. Una prova per valore, nessuna misura di velocità, scelta su `last_action` non verificata. Corretta una lettura sbagliata: azioni grandi non indicano instabilità (anche N=0 arriva a 2-4). Prima (2026-11-19): ricerca sugli accessori di un R1 EDU (gantry, batteria di scorta, mani, calcolo, arresto di emergenza; guida 29): fonti in conflitto sul gantry (incluso o no), nessun risultato su CE. Prima (2026-11-10): panoramica concettuale su NVIDIA GR00T (modelli VLA N1.x, GEAR-SONIC, Isaac Sim/Lab, Newton, Cosmos) e su quando si usano i VLA, da ricerche web (guida 28; fonti in conflitto segnalate). Prima: A3 (guida 27, sola lettura): rumore sull'actor (gravità ±0,05, vel. giunti ±1,5), eventi (push ogni 5-6 s fino a 0,5 m/s, attrito 0,3-1,6, bias encoder ±0,015, baricentro ±0,05 m), **non** randomizzati massa/PD/ritardi. Misura `--vx 0.7` (26.9): media **0,757** (108% del comando), dev. std 0,179, minimo −0,031 (rallentamento improvviso, causa non nota), nessuna caduta. Prima: B2 (guida 26): script `r1_measure_velocity.py` + prima misura dell'utente a `--vx 0.3`: **media 0,290 m/s** (comando 0,3), dev. std 0,024, inclinazione max 1,7°, deriva laterale 0,24 m su 5 m, yaw +0,4-0,5°/s; spostamento/orologio reale 0,254 m/s → simulatore ~87% del tempo reale (inferenza). Spiegati `rt/lowstate`, `rt/lowcmd`, `rt/sportmodestate` (guida 26.7). Le altre prove (le prove vanno fatte dall'utente: serve il tasto 9). Prima: A2, ONNX aperto (guida 25). B1: l'utente dice di aver fatto prove, ma **gli esiti non sono registrati** (la tabella proposta era vuota). Prima: A4 (struttura di un task mjlab, guida 24), A1 (ricompense), `AGENTS.md`, guida spostata in `docs/`.
- Prossimo passo (aperto: domande a Unitree su camera, Jetson, variante; licenza YOLO/SMPL; i prossimi passi del saluto sono nel suo AGENTS.md): completare B6 (N=0 e N=1 con la misura `--skip 8 --duration 20`, N=2 ripetuto, eventuale variante su `last_action`); poi decidere. Candidati: **B3** (spinte), **B5** (confronto `r1.xml`/`R1_C++.xml`), **C3** (livello alto che sceglie `vx`/`vy`/`wz`, per vedere la gerarchia), **B4** (applauso ibrido). In sospeso: rallentamento a `--vx 0.7` (causa non nota).
