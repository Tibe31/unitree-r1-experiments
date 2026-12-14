#!/usr/bin/env bash
# Lancia simulatore e controllore (due processi, solo DDS) per le prove A/B/C, N ripetizioni ciascuna, poi stampa la tabella.
# Uso:  ./run_test.sh [A|B|C|D|E|tutte] [ripetizioni]      A = fermo senza saluto, B = fermo + saluto, C = camminata lenta + saluto
# Variabili: OUT_ROOT=cartella dei risultati (default: out); VIEW=1 apre la finestra di MuJoCo (tasto C: punti di contatto, F: forze)
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$HERE/.venv/bin/python"                                  # unico ambiente del progetto
[ -x "$PY" ] || { echo "manca $PY: crea l'ambiente come descritto nel README"; exit 1; }
SCEN="${1:-tutte}"; REPS="${2:-3}"
if [ "$SCEN" = "tutte" ]; then LIST="A B C D E"; else LIST="$SCEN"; fi
cd "$HERE"
OUT_ROOT="${OUT_ROOT:-out}"
for s in $LIST; do
  case "$s" in                                               # parametri del controllore per ogni prova
    A) CTL_ARGS="--vx 0.0 --stand-time 0.0 --test-marker" ;;                                # fermo, il braccio lo decide la policy
    B) CTL_ARGS="--vx 0.0 --stand-time 0.0 --wave-start 5.0 --test-marker" ;;               # fermo, saluto 5 s dopo l'avvio della policy
    C) CTL_ARGS="--vx 0.3 --stand-time 0.0 --wave-start 5.0 --test-marker" ;;               # camminata lenta (0,3 m/s), saluto a regime
    D) CTL_ARGS="--vx 0.0 --stand-time 0.0 --wave-start 5.0 --mask-arm-obs --test-marker" ;;   # come B, ma la policy non vede il braccio destro
    E) CTL_ARGS="--vx 0.3 --stand-time 0.0 --wave-start 5.0 --mask-arm-obs --test-marker" ;;   # come C, ma la policy non vede il braccio destro
    *) echo "prova sconosciuta: $s"; exit 1 ;;
  esac
  for r in $(seq 1 "$REPS"); do
    OUT="$OUT_ROOT/$s/$r"; rm -rf "$OUT"; mkdir -p "$OUT"
    echo "=== prova $s, ripetizione $r"
    "$PY" -u sim_ground.py --out "$OUT" ${VIEW:+--viewer} > "$OUT/sim.log" 2>&1 &   # simulatore: attende il primo comando
    SIM=$!
    sleep 3
    "$PY" -u wave_controller.py $CTL_ARGS --out "$OUT" > "$OUT/controller.log" 2>&1 &  # controllore
    CTL=$!
    wait $SIM                                                # il simulatore decide quando finire
    kill $CTL 2>/dev/null; wait $CTL 2>/dev/null
    tail -1 "$OUT/sim.log"
  done
done
"$PY" summarize.py "$OUT_ROOT" $LIST
