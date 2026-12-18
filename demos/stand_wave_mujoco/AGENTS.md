# AGENTS.md — progetto `stand_wave_mujoco` (equilibrio mentre il robot saluta)

Per chi riparte da zero. **Prima leggi `~/unitree-r1-experiments/AGENTS.md`** (chi è l'utente, regole di lavoro, ambiente: italiano, sta imparando, distingui verificato/non verificato, commit solo su richiesta, push li fa l'utente, spiega prima di agire quando lo chiede, commenta ogni riga del codice nuovo).
**Ultimo aggiornamento:** 2026-12-11.

## Scopo
Verificare in simulazione se la policy `lungo1` (24 giunti, camminata) resta in equilibrio con i piedi a terra mentre il braccio destro esegue il saluto. Progetto **isolato**: non mescolarlo con `greet_unitree_mujoco` né con la guida principale (solo un puntatore).

## Stato (misurato)
- A (fermo, nessun saluto) in piedi; B (fermo + saluto) e C (0,3 m/s + saluto) **cadono 10/10** a ~1,4 s dal saluto; D ed E (stesse prove con osservazioni del braccio destro nascoste alla policy, `--mask-arm-obs`) **non cadono mai** (inclinazione ≤ 3°). Dettagli, limiti e passi successivi: `README.md`, `docs/guida.md`.
- Spinte (2026-12-10, guida 6c): nessuna caduta fino a 1,1 m/s (training: 0,5) in A e D; cadute da 1,6 (D) o 1,6-2,2 (A) m/s. Il margine di D è appena più basso.
- Robustezza (2026-12-11, guida 6d): un'imperfezione per volta **regge** ritardo comando ≤40 ms (cade a 60), +2 kg al polso, massa ×0,9–1,2, guadagni ×0,7–1,15. **Insieme** (40 ms + 1 kg + guadagni ×0,85) D cade 4/4, A resta in piedi. Con 40 ms o guadagni ×0,7 cade anche con una spinta da 1,1 m/s. Il modello HA limiti di coppia (33–60 N·m): una frase del piano che diceva il contrario era sbagliata.
- Non provato: ritardo dello stato (implementato, `--state-delay-ms`), attrito, rumore sensori, robot reale. Senza ritardo le ripetizioni sono deterministiche; col ritardo (orologio reale) no, ma le ripetute coincidono.
- Sezioni didattiche della guida (spiegazioni per capire il training, **nessun codice nuovo**): 8.7 mappa dei file, 8.8 ingressi/uscite (vedere ≠ ordinare), 8.9 cosa succede in un training, 8.10 quadro generale, 8.11 vocabolario (policy, PPO, critic, ricompense), 8.12 voti e salto a piedi pari, 8.13 chi legge la ricetta (manager), 9 e 9.1 più compiti, VLA, orchestratore, ricompense per le flessioni (conoscenza generale, non verificata). Stato: il training robusto è ancora solo un piano; prossimo passo proposto = passo 0a (script `scan_arm_poses.py`, sola lettura) su richiesta dell'utente.
- Riferimento dei prossimi passi: ritardo dello stato; **training più robusto con architettura 3 (gambe e vita apprese, braccia pilotate da fuori con generatore casuale; guida sezioni 7 e 8: scelta e piano, non implementato)** e randomizzazione di ritardo/massa/guadagni; lista "cosa manca prima del robot reale" nel README.

## Regole specifiche
1. Due processi separati (`sim_ground.py`, `wave_controller.py`) che parlano **solo via DDS** (dominio 1, `lo`). Non fonderli in un programma.
2. Un solo processo scrive su `rt/lowcmd`.
3. Il robot parte già in piedi e la policy gira da subito (`--stand-time 0`); la rampa di 3 s lo fa cadere (senza band).
4. Il test usa `reserve[0]` di `LowCmd` come marcatore, solo con `--test-marker`: mai sul robot reale. Tutte le opzioni del gruppo "SOLO TEST" (`--cmd-delay-ms`, `--state-delay-ms`, `--kp-scale`, `--kd-scale`, `--mask-arm-obs`, `--test-marker`; nel simulatore `--payload`, `--mass-scale`, `--push`) restano spente di default.
4b. `safety.py` e `perturb.py` non importano MuJoCo né DDS: devono restare così, perché `safety.py` serve anche sul robot vero. I limiti dei giunti si leggono da `data/joint_limits.json` (da `export_joint_limits.py`), non si scrivono a mano.
4c. Dominio DDS e interfaccia sono argomenti (`--domain`, `--iface`), non costanti nel codice. Gli scenari di `run_robust.sh`/`run_push.sh` sono UN argomento: `"A D"` fra virgolette.
4d. Un processo lanciato con `nohup ... &` da una sessione `wsl.exe -d Ubuntu -- bash -s` muore alla fine della sessione: lanciare in primo piano (le serie sono riprendibili).
5. Ambiente: un solo `.venv` in questa cartella (vedi README); `out*/` e `.venv/` non vanno nel repo.
6. `VIEW=1` apre la finestra di MuJoCo (tasto C contatti, F forze); chiusura ordinata del viewer obbligatoria (altrimenti segfault). Il log contiene i contatti piede-pavimento.
7. Il codice della policy/training vive in `~/workspace/unitree_rl_mjlab`: non modificarlo da qui.

## Dove sta cosa
`sim_ground.py`, `wave_controller.py`, `arm_wave.py`, `safety.py`, `perturb.py`, `export_joint_limits.py`, `run_test.sh`, `summarize.py`, `run_push.sh`, `summarize_push.py`, `run_robust.sh`, `summarize_robust.py`, `data/r1_policy_lungo1.onnx`, `data/joint_limits.json`, `README.md`, `docs/guida.md`.
