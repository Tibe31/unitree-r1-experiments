"""Tabella delle prove di spinta: per ogni scenario, direzione e istante della spinta, l'esito a ogni intensita'.
"ok N°" = resta in piedi (N = inclinazione massima del bacino dopo la spinta); "CADE" = caduto; "-" = non provato (si e' gia' caduti con una spinta minore)."""
import json  # lettura dei log
import sys  # argomenti
from pathlib import Path  # percorsi

import numpy as np  # statistiche


def cell(path):  # esito di una prova
    if not path.exists():  # prova non fatta
        return "-"  # non provata
    d = json.loads(path.read_text())  # log della prova
    if d["fell_at"] is not None:  # e' caduto
        return "CADE"  # esito
    t = np.array(d["t"]); tilt = np.array(d["tilt"])  # tempi e inclinazioni
    after = t >= (d["push"]["t"] if d["push"] else 0.0)  # campioni dopo la spinta
    return "ok %.0f°" % np.degrees(tilt[after].max())  # inclinazione massima dopo la spinta


def main():  # tabella
    root = Path(sys.argv[1]); scens = sys.argv[2:] or ["A", "D"]  # cartella dei risultati, scenari
    for s in scens:  # per ogni scenario
        runs = {}  # (direzione, istante) -> {intensita': percorso}
        for f in (root / s).glob("*/sim_log.json"):  # tutti i log di questo scenario
            d, t, m = f.parent.name.split("_")  # nome: direzione_istante_intensita'
            runs.setdefault((d, float(t)), {})[float(m)] = f  # raggruppo
        mags = sorted({m for r in runs.values() for m in r})  # tutte le intensita' provate
        print("\nScenario %s (spinta = velocita' aggiunta al bacino, m/s; il training arriva a 0,5 in x e y)" % s)  # titolo
        print("%-6s %-9s " % ("dir.", "istante") + " ".join("%9.2f" % m for m in mags))  # intestazione
        for (d, t), r in sorted(runs.items()):  # una riga per direzione e istante
            print("%-6s %-9s " % (d, "%.1f s" % t) + " ".join("%9s" % cell(r[m]) if m in r else "%9s" % "-" for m in mags))  # esiti


if __name__ == "__main__":  # eseguito come programma
    main()  # parte
