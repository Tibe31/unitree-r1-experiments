# Log delle prove del 2026-12-02 (solo JSON, senza immagini)

Ogni cartella contiene, per scenario, `sim_log.json` (simulatore) e `controller_log.json` (controllore). Tempi in secondi di simulazione dopo il primo `LowCmd`.
Le prove 1-6 sono state fatte con il codice dell'esperimento DDS prima del riordino (cartella `greet_unitree_mujoco` già così, ambienti Python ancora due); a ogni prova il comportamento atteso era identico.

| Cartella | Prova |
|---|---|
| `1_tutti_gli_scenari` | persona, manichino, vuota, oggetti (esito: 1 saluto, FALLITO con 2 rilevamenti su 260, 0, 0) |
| `2_persona_ripetizione_1..3` | tre ripetizioni indipendenti dello scenario persona (1 saluto ogni volta) |
| `3_persona_con_finestra_mujoco` | persona con `--viewer` (finestra di MuJoCo aperta) |
| `4_persona_finestrina_salvata_su_file` | persona con la finestrina in modalità `VIEW=save` |
| `5_persona_dopo_pulizia_codice` | persona dopo aver tolto codice inutilizzato |
| `6_persona_con_due_finestre` | persona con finestra di MuJoCo e finestrina pygame |
