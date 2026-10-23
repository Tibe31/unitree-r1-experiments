#!/usr/bin/env bash
# Copia i file modificati/aggiunti dal workspace (dove si lavora e si lancia il simulatore) in questo repo.
# Uso: ./sync.sh [percorso_workspace]   (default: ~/workspace)
set -euo pipefail
WS="${1:-$HOME/workspace}"
cd "$(dirname "$0")"
FILES=(
  unitree_mujoco/simulate_python/config.py
  unitree_mujoco/simulate_python/unitree_mujoco.py
  unitree_mujoco/simulate_python/unitree_sdk2py_bridge.py
  unitree_sdk2_python/example/r1/low_level/r1_low_level_example.py
  unitree_sdk2_python/example/r1/low_level/r1_arm_example.py
  unitree_sdk2_python/example/r1/low_level/r1_leg_example.py
)
for f in "${FILES[@]}"; do
  mkdir -p "$(dirname "$f")"
  cp "$WS/$f" "$f"
  echo "copiato $f"
done
