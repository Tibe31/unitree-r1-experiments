#!/usr/bin/env bash
# Serie di prove di SPINTA: a un istante scelto si somma una velocita' al bacino (come l'evento push_robot del training) e si guarda se il robot cade.
# Uso:  ./run_push.sh [scenari]        scenari: A (fermo, nessun saluto) e/o D (fermo + saluto, osservazioni del braccio azzerate); default "A D"
# Variabili: PUSH_TIMES (s dal primo comando; il saluto va da ~4,9 s a ~9,5 s), PUSH_MAGS (m/s, in ordine crescente), OUT_ROOT (default out_push)
# Per ogni scenario, direzione e istante le intensita' si provano in ordine crescente e ci si ferma alla prima caduta. Riprendibile: salta le prove gia' fatte.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$HERE/.venv/bin/python"
[ -x "$PY" ] || { echo "manca $PY"; exit 1; }
SCEN="${1:-A D}"; TIMES="${PUSH_TIMES:-5.4 7.0}"; MAGS="${PUSH_MAGS:-0.5 0.8 1.1}"; OUT_ROOT="${OUT_ROOT:-out_push}"
cd "$HERE"
for s in $SCEN; do
  case "$s" in
    A) CTL_ARGS="--vx 0.0 --stand-time 0.0 --test-marker" ;;                                          # riferimento: nessun saluto
    D) CTL_ARGS="--vx 0.0 --stand-time 0.0 --wave-start 5.0 --mask-arm-obs --test-marker" ;;          # saluto con osservazioni del braccio azzerate
    *) echo "scenario sconosciuto: $s"; exit 1 ;;
  esac
  for d in x+ x- y+ y-; do                                                              # direzioni: avanti, indietro, sinistra, destra del robot
    case "$d" in x+) SX=1; SY=0 ;; x-) SX=-1; SY=0 ;; y+) SX=0; SY=1 ;; y-) SX=0; SY=-1 ;; esac
    for t in $TIMES; do
      for m in $MAGS; do
        OUT="$OUT_ROOT/$s/${d}_${t}_${m}"
        VX=$(awk -v m="$m" -v k="$SX" 'BEGIN{print m*k}'); VY=$(awk -v m="$m" -v k="$SY" 'BEGIN{print m*k}')
        DUR=$(awk -v t="$t" 'BEGIN{print t+3.0}')                                       # la prova finisce 3 s dopo la spinta
        if [ ! -f "$OUT/sim_log.json" ]; then
          rm -rf "$OUT"; mkdir -p "$OUT"
          "$PY" -u sim_ground.py --out "$OUT" --duration "$DUR" --push "$t" "$VX" "$VY" > "$OUT/sim.log" 2>&1 &
          SIM=$!
          sleep 3
          "$PY" -u wave_controller.py $CTL_ARGS --out "$OUT" > "$OUT/controller.log" 2>&1 &
          CTL=$!
          wait $SIM
          kill $CTL 2>/dev/null; wait $CTL 2>/dev/null
        fi
        if grep -q '"fell_at": null' "$OUT/sim_log.json" 2>/dev/null; then echo "$s $d t=$t v=$m: in piedi"; else echo "$s $d t=$t v=$m: CADUTO"; break; fi   # alla prima caduta non provo intensita' maggiori
      done
    done
  done
done
"$PY" summarize_push.py "$OUT_ROOT" $SCEN
