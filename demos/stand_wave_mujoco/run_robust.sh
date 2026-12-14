#!/usr/bin/env bash
# Serie di prove di ROBUSTEZZA: ritardo del comando/dello stato, massa, guadagni dei motori. Una prova = un'imperfezione alla volta.
# Uso:  ./run_robust.sh [scenari]      scenari: A (fermo, nessun saluto) e/o D (fermo + saluto, osservazioni del braccio azzerate); default "A D"
# Variabili: CASES = elenco di casi "etichetta|opzioni_simulatore|opzioni_controllore" separati da ";" (default: la griglia qui sotto),
#            OUT_ROOT (default out_robust), DURATION (s simulati dopo il primo comando, default 14; il saluto va da 5 a 9,6 s).
# Riprendibile: salta le prove che hanno gia' il log. La prova senza imperfezioni si chiama "base".
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$HERE/.venv/bin/python"
[ -x "$PY" ] || { echo "manca $PY"; exit 1; }
SCEN="${1:-A D}"; OUT_ROOT="${OUT_ROOT:-out_robust}"; DURATION="${DURATION:-14}"
DEFAULT_CASES="base||;\
cmd20||--cmd-delay-ms 20;cmd40||--cmd-delay-ms 40;cmd60||--cmd-delay-ms 60;cmd80||--cmd-delay-ms 80;\
payload0.5|--payload 0.5|;payload1|--payload 1|;payload2|--payload 2|;\
mass0.9|--mass-scale 0.9|;mass1.1|--mass-scale 1.1|;mass1.2|--mass-scale 1.2|;\
gain0.7||--kp-scale 0.7 --kd-scale 0.7;gain0.85||--kp-scale 0.85 --kd-scale 0.85;gain1.15||--kp-scale 1.15 --kd-scale 1.15"
CASES="${CASES:-$DEFAULT_CASES}"
cd "$HERE"
for s in $SCEN; do
  case "$s" in
    A) CTL_ARGS="--vx 0.0 --stand-time 0.0 --test-marker" ;;                                            # riferimento: nessun saluto
    D) CTL_ARGS="--vx 0.0 --stand-time 0.0 --wave-start 5.0 --mask-arm-obs --test-marker" ;;            # saluto con osservazioni del braccio azzerate
    *) echo "scenario sconosciuto: $s"; exit 1 ;;
  esac
  IFS=';' read -ra LIST <<< "$CASES"
  for c in "${LIST[@]}"; do
    IFS='|' read -r LABEL SIM_X CTL_X <<< "$c"                                                          # etichetta | opzioni del simulatore | opzioni del controllore
    OUT="$OUT_ROOT/$s/$LABEL"
    if [ ! -f "$OUT/sim_log.json" ]; then
      rm -rf "$OUT"; mkdir -p "$OUT"
      "$PY" -u sim_ground.py --out "$OUT" --duration "$DURATION" $SIM_X > "$OUT/sim.log" 2>&1 &
      SIM=$!
      sleep 3
      "$PY" -u wave_controller.py $CTL_ARGS $CTL_X --out "$OUT" > "$OUT/controller.log" 2>&1 &
      CTL=$!
      wait $SIM
      kill $CTL 2>/dev/null; wait $CTL 2>/dev/null
    fi
    if grep -q '"fell_at": null' "$OUT/sim_log.json" 2>/dev/null; then echo "$s $LABEL: in piedi"; else echo "$s $LABEL: CADUTO"; fi
  done
done
"$PY" summarize_robust.py "$OUT_ROOT" $SCEN
