#!/usr/bin/env python3
"""Unisce sim_log.json e controller_log.json di ogni scenario in una tabella (solo libreria standard)."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE / os.environ.get("OUT_ROOT", "out")


def load(p):
    try:
        return json.loads(p.read_text())
    except Exception:
        return None


print("\n%-10s %-14s %6s %9s %9s %9s %9s %8s %9s %s" % (
    "scenario", "atteso", "saluti", "1o rilev", "in campo", "braccio", "max conf", "trasp.ms", "cam->cmd", "esito"))
for sc in sys.argv[1:]:
    s, c = load(ROOT / sc / "sim_log.json"), load(ROOT / sc / "controller_log.json")
    if not s or not c:
        print("%-10s log mancanti (sim: %s, controllore: %s): vedi %s/%s/*.log" % (sc, bool(s), bool(c), ROOT, sc))
        continue
    person = sc in ("persona", "manichino")
    waves = c["wave_starts_stamp"]
    fc = s["first_cmd_sim"] or 0.0
    first_det = None if c["first_detection_stamp"] is None else round(c["first_detection_stamp"] - fc, 2)
    arm = s["arm_raised_rel"][0] if s["arm_raised_rel"] else None
    # esito: i saluti DECISI dal controllore e le volte che il braccio si e' ALZATO davvero nel simulatore devono coincidere con l'atteso
    expected = 1 if person else 0
    ok = len(waves) == expected and len(s["arm_raised_rel"]) == expected
    print("%-10s %-14s %6d %9s %9s %9s %9.2f %8s %9s %s" % (
        sc, "1 saluto" if person else "nessun saluto", len(waves), first_det, s["gt_in_frame_rel"], arm, c["max_conf"],
        (c["transport_ms"] or {}).get("mediana"), (c["camera_to_wave_ms"] or [None])[0], "OK" if ok else "FALLITO"))
print("\ntempi in secondi di simulazione dopo il primo LowCmd; 'in campo' = corpo intero nell'immagine (verita' a terra);"
      "\n'braccio' = istante in cui il polso supera di 5 cm la spalla nel simulatore (prova che il comando DDS ha mosso il braccio);"
      "\n'trasp.ms' = ritardo di trasporto DDS dell'immagine; 'cam->cmd' = dalla pubblicazione dell'immagine al comando di saluto.")
