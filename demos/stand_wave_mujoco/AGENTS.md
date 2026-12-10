# AGENTS.md — progetto `stand_wave_mujoco` (equilibrio mentre il robot saluta)

Per chi riparte da zero. **Prima leggi `~/unitree-r1-experiments/AGENTS.md`** (chi è l'utente, regole di lavoro, ambiente: italiano, sta imparando, distingui verificato/non verificato, commit solo su richiesta, push li fa l'utente, spiega prima di agire quando lo chiede, commenta ogni riga del codice nuovo).
**Ultimo aggiornamento:** 2026-12-04.

## Scopo
Verificare in simulazione se la policy `lungo1` (24 giunti, camminata) resta in equilibrio con i piedi a terra mentre il braccio destro esegue il saluto. Progetto **isolato**: non mescolarlo con `greet_unitree_mujoco` né con la guida principale (solo un puntatore).

## Stato (misurato)
- A (fermo, nessun saluto) in piedi; B (fermo + saluto) e C (0,3 m/s + saluto) **cadono 10/10** a ~1,4 s dal saluto; D ed E (stesse prove con osservazioni del braccio destro nascoste alla policy, `--mask-arm-obs`) **non cadono mai** (inclinazione ≤ 3°). Dettagli, limiti e passi successivi: `README.md`, `docs/guida.md`.
- Spinte (2026-12-10, guida 6c): nessuna caduta fino a 1,1 m/s (training: 0,5) in A e D; cadute da 1,6 (D) o 1,6-2,2 (A) m/s. Il margine di D è appena più basso.
- Non provato: variazioni di massa/attrito/ritardo, robot reale. Le ripetizioni sono deterministiche: non danno variabilità.

## Regole specifiche
1. Due processi separati (`sim_ground.py`, `wave_controller.py`) che parlano **solo via DDS** (dominio 1, `lo`). Non fonderli in un programma.
2. Un solo processo scrive su `rt/lowcmd`.
3. Il robot parte già in piedi e la policy gira da subito (`--stand-time 0`); la rampa di 3 s lo fa cadere (senza band).
4. Il test usa `reserve[0]` di `LowCmd` come marcatore: solo per il test.
5. Ambiente: un solo `.venv` in questa cartella (vedi README); `out*/` e `.venv/` non vanno nel repo.
6. `VIEW=1` apre la finestra di MuJoCo (tasto C contatti, F forze); chiusura ordinata del viewer obbligatoria (altrimenti segfault). Il log contiene i contatti piede-pavimento.
7. Il codice della policy/training vive in `~/workspace/unitree_rl_mjlab`: non modificarlo da qui.

## Dove sta cosa
`sim_ground.py`, `wave_controller.py`, `arm_wave.py`, `run_test.sh`, `summarize.py`, `data/r1_policy_lungo1.onnx`, `README.md`, `docs/guida.md`.
