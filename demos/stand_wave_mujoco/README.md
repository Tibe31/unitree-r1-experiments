# stand_wave_mujoco — il robot R1 saluta restando in equilibrio (piedi a terra, simulazione)

Domanda: la policy di camminata già addestrata (`lungo1`) riesce a restare in piedi mentre il braccio destro esegue un saluto scritto a mano? Serve un nuovo training?
Progetto **isolato** (non dipende da `greet_unitree_mujoco`). Solo simulazione: nessuna prova sul robot reale.

## Risultato in una riga
**Senza modifiche cade (10 prove su 10, circa 1,4 s dopo l'inizio del saluto). Nascondendo alla policy le osservazioni del braccio destro resta in piedi (10 prove su 10), anche camminando a 0,3 m/s.** Per questo caso non serve un training.

| Prova | Comando | Braccio destro | Caduto | Inclinazione max del bacino durante il saluto |
|---|---|---|---|---|
| A | fermo | deciso dalla policy (nessun saluto) | 0/5 | 0,9° (riferimento) |
| B | fermo | saluto, policy con osservazioni vere | **5/5 @ 6,4 s** | 105° |
| C | 0,3 m/s | saluto, policy con osservazioni vere | **5/5 @ 7,1 s** | 105° |
| D | fermo | saluto, osservazioni del braccio **nascoste** | 0/5 | 2,0°, spostamento 2,5 cm |
| E | 0,3 m/s | saluto, osservazioni del braccio **nascoste** | 0/5 | 3,0°, avanza 1,4 m in 4,6 s (0,31 m/s) |

Il saluto parte 5 s dopo l'avvio della policy e dura 4,6 s (`arm_wave.py`). Dettagli, limiti e cosa non è stato provato: `docs/guida.md`.

**Robustezza (2026-12-11, guida 6d):** con un'imperfezione per volta il robot regge ritardo del comando fino a 40 ms (cade a 60), +2 kg al polso, massa ×0,9…×1,2, guadagni ×0,7…×1,15. **Insieme** (40 ms + 1 kg + guadagni ×0,85) il saluto cade 4/4; senza saluto resta in piedi. Con 40 ms di ritardo o guadagni ×0,7 cade anche con una spinta di 1,1 m/s, sopportata senza difetti.

## Cosa manca prima del robot reale (lista di controllo, NON verificata)
1. Misurare sul robot il ritardo comando→movimento e stato→controllore (la soglia in simulazione è 40–60 ms), la frequenza e la regolarità di `rt/lowstate`.
2. Dominio DDS e interfaccia di rete (`--domain`, `--iface`), gestione di `mode_machine` e CRC del messaggio, modalità di controllo del robot: non gestiti né verificati.
3. Limiti di coppia, velocità e posizione del robot vero (qui: quelli del modello). Arresto di emergenza fisico sempre in mano a una persona; prima prove con il robot sospeso.
4. Il controllore gira in Python a 200 Hz nello stesso processo: la sua latenza reale va misurata (`state_age_max_ms` in `controller_stats.json` dà un'idea nelle prove).
5. Messa in tensione graduale (oggi la prova parte con il robot già in posa e policy da subito: va ripensata) e stato "smorza e fermati" (`--stale-ms`, inclinazione oltre 1 rad).
6. `--test-marker`, `--mask-arm-obs` e tutti i `SOLO TEST` non vanno usati.

## Come funziona (due processi, solo DDS)
```
sim_ground.py  <-- rt/lowcmd -------- wave_controller.py
 (MuJoCo, robot a terra,  -- rt/lowstate -->  (policy ONNX a 50 Hz + saluto, PD a 200 Hz)
  nessuna finestra, log 50 Hz)
```
`wave_controller.py` sostituisce, ogni 20 ms, i 5 bersagli del braccio destro calcolati dalla policy con quelli di `arm_wave.py`; gambe e vita restano alla policy.
Con `--mask-arm-obs` azzera inoltre, negli ingressi della rete, posizione e velocità di quei 5 giunti (come se il braccio fosse a riposo).
Il robot parte già in piedi (posa di default, bacino a 0,76 m) e la policy gira dal primo istante (`--stand-time 0`): con i giunti a zero e la rampa di 3 s cade prima che la policy parta.

## Come si lancia
```bash
cd ~/unitree-r1-experiments/demos/stand_wave_mujoco
# ambiente (una volta): Python 3.11
uv venv --python 3.11 .venv && uv pip install --python .venv/bin/python -r requirements.txt
uv pip install --python .venv/bin/python --no-deps -e ~/workspace/unitree_sdk2_python     # SDK di Unitree (clone esterno)
./run_test.sh tutte 5        # prove A B C D E, 5 ripetizioni ciascuna (circa 12 minuti), poi la tabella
./run_test.sh B 1            # una sola prova
VIEW=1 ./run_test.sh B 1     # una prova con la finestra di MuJoCo
./run_push.sh "A D"          # serie di spinte (velocita' sommata al bacino) durante il saluto; ripresa automatica; tabella in fondo
./run_robust.sh A              # ritardo, massa, guadagni dei motori, uno scenario alla volta (A oppure D); ripresa automatica; tabella in fondo
```
Opzioni dei processi (tutte spente di default; il gruppo "SOLO TEST" non va usato sul robot reale): `wave_controller.py --cmd-delay-ms --state-delay-ms --kp-scale --kd-scale --mask-arm-obs --test-marker`, `sim_ground.py --payload KG --mass-scale S`. Rete: `--domain`, `--iface` in entrambi.
**Nota:** gli scenari di `run_robust.sh` e `run_push.sh` sono UN solo argomento: più scenari vanno fra virgolette (`./run_robust.sh "A D"`); senza virgolette (`./run_robust.sh A D`) parte solo il primo.
**Nella finestra di MuJoCo:** tasto `C` = punti di contatto (un disco sotto ogni suola che tocca il pavimento), tasto `F` = forze di contatto (frecce). Il robot parte appena arriva il controllore; chiudendo la finestra la prova si interrompe.
I risultati finiscono in `out_test/<prova>/<n>/` (ignorati da git): `sim_log.json`, `sim.log`, `controller.log`.
Il log registra anche i contatti dei piedi con il pavimento (contatti e forza normale per piede, contatti di altre parti del corpo). Verifica [misurato]: nella prova A la forza normale totale sui piedi è 283,7 N contro un peso del robot di 283,8 N. La tabella ha due colonne in più: `2 piedi%` (tempo con entrambi i piedi a terra durante il saluto) e `altri` (contatti col pavimento di parti che non sono piedi).

## File
| File | Cosa fa |
|---|---|
| `sim_ground.py` | Simulatore (finestra opzionale con `--viewer`), robot a terra; usa il bridge di Unitree (`unitree_mujoco/simulate_python`); scrive `sim_log.json` |
| `wave_controller.py` | Controllore: `PolicyController` (in `unitree_sdk2_python/example/r1/low_level/`) + saluto sul braccio destro |
| `arm_wave.py` | Traiettoria del saluto (copia di quella di `greet_unitree_mujoco`) |
| `run_test.sh`, `summarize.py` | Lancio delle prove A-E e tabella |
| `run_push.sh`, `summarize_push.py` | Serie di spinte sul bacino (`--push T VX VY` del simulatore) e tabella degli esiti |
| `run_robust.sh`, `summarize_robust.py` | Serie di robustezza (ritardo, massa, guadagni) e tabella |
| `safety.py`, `perturb.py`, `export_joint_limits.py` | Livello di sicurezza (limiti, watchdog), ritardi di prova, generatore di `data/joint_limits.json` dal modello |
| `data/r1_policy_lungo1.onnx`, `data/joint_limits.json` | La policy (copia) e i limiti dei 24 giunti letti dal modello |
| `docs/guida.md` | Cosa si è fatto, misurato e non verificato |
