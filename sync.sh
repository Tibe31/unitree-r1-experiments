#!/usr/bin/env bash
# Allinea questo repo ai file che hai modificato o creato nei due cloni ufficiali di Unitree.
#
# Per ogni clone chiede a git quali file sono diversi dall'originale (modificati + nuovi non ignorati),
# li copia qui nello stesso percorso e rimuove da qui i file che nel clone sono tornati identici
# all'originale o non esistono piu'.
#
# Uso: ./sync.sh [-n|--dry-run] [percorso_workspace]     (default: ~/workspace)
#   -n   mostra cosa farebbe, senza toccare nulla
set -euo pipefail

DRY=0
WS="$HOME/workspace"
for arg in "$@"; do
  case "$arg" in
    -n|--dry-run) DRY=1 ;;
    *) WS="$arg" ;;
  esac
done

cd "$(dirname "$0")"

CLONES=(unitree_mujoco unitree_sdk2_python)
# Non copiare: ambienti virtuali, cache, log, cartelle di editor
EXCLUDE='(^|/)(\.venv|venv|__pycache__|\.git|\.idea|\.vscode)(/|$)|\.pyc$|\.TXT$|\.log$'
MAX_BYTES=1048576   # file piu' grandi di 1 MB: saltati (mesh, dati, binari)

declare -A WANT=()

for c in "${CLONES[@]}"; do
  [ -d "$WS/$c/.git" ] || { echo "Errore: $WS/$c non e' un clone git" >&2; exit 1; }
  while IFS= read -r -d '' f; do
    rel="$c/$f"
    [[ "$f" =~ $EXCLUDE ]] && continue
    [ -f "$WS/$rel" ] || continue            # file cancellato nel clone
    if (( $(stat -c %s "$WS/$rel") > MAX_BYTES )); then
      echo "salto (>1 MB): $rel"
      continue
    fi
    WANT["$rel"]=1
  done < <(git -C "$WS/$c" ls-files -m -o --exclude-standard -z)
done

for rel in $(printf '%s\n' "${!WANT[@]}" | sort); do
  if (( DRY )); then
    echo "copierebbe  $rel"
  else
    mkdir -p "$(dirname "$rel")"
    cp "$WS/$rel" "$rel"
    echo "copiato     $rel"
  fi
done

# Rimuove da qui i file tracciati che non sono piu' diversi dall'originale
while IFS= read -r -d '' t; do
  [[ -n "${WANT[$t]:-}" ]] && continue
  if (( DRY )); then
    echo "rimuoverebbe $t"
  else
    rm -f -- "$t"
    echo "rimosso      $t"
  fi
done < <(git ls-files -z -- "${CLONES[@]}")

if (( ! DRY )); then
  find "${CLONES[@]}" -type d -empty -delete 2>/dev/null || true
fi
