#!/usr/bin/env bash
# Lancia simulatore e controllore per uno o piu' scenari e stampa la tabella dei risultati.
# Uso:  ./run_experiment.sh [persona|manichino|vuota|oggetti|tutti] [opzioni di greet_sim.py, es. --distance 3.0]
# Variabili: OUT_ROOT=cartella dei risultati; VIEW=1 apre la finestrina della camera; VIEW=save salva fotogrammi senza finestra
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$HERE/.venv/bin/python"                                       # unico ambiente del progetto (simulatore, controllore, finestrina)
[ -x "$PY" ] || { echo "manca $PY: crea l'ambiente come descritto nel README"; exit 1; }
SCEN="${1:-tutti}"; shift || true
if [ "$SCEN" = "tutti" ]; then LIST="persona manichino vuota oggetti"; else LIST="$SCEN"; fi
cd "$HERE"
export OUT_ROOT="${OUT_ROOT:-out}"      # cartella dei risultati (per non sovrascrivere altre esecuzioni)
for s in $LIST; do
  OUT="$OUT_ROOT/$s"; rm -rf "$OUT"; mkdir -p "$OUT"
  echo "=== scenario: $s"
  "$PY" -u greet_sim.py --scenario "$s" --out "$OUT" "$@" > "$OUT/sim.log" 2>&1 &
  SIM=$!
  sleep 3
  "$PY" -u greet_controller.py --out "$OUT" > "$OUT/controller.log" 2>&1 &
  CTL=$!
  VWR=""
  if [ "${VIEW:-0}" = "1" ]; then            # VIEW=1: finestrina con riquadri di YOLO
    "$PY" -u camera_viewer.py > "$OUT/viewer.log" 2>&1 & VWR=$!
  elif [ "${VIEW:-0}" = "save" ]; then       # VIEW=save: niente finestra, salva alcuni fotogrammi in $OUT/viewer
    "$PY" -u camera_viewer.py --no-window --save-dir "$OUT/viewer" --save-every 15 > "$OUT/viewer.log" 2>&1 & VWR=$!
  fi
  wait $SIM
  for i in $(seq 1 20); do kill -0 $CTL 2>/dev/null || break; sleep 1; done
  kill $CTL 2>/dev/null; wait $CTL 2>/dev/null
  if [ -n "$VWR" ]; then for i in 1 2 3 4 5 6 7 8; do kill -0 $VWR 2>/dev/null || break; sleep 1; done; kill $VWR 2>/dev/null; fi
done
python3 summarize.py $LIST
