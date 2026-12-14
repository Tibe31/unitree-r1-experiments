"""Tabella delle prove di robustezza (ritardo, massa, guadagni). Una riga per prova: esito, inclinazione, coppie, interventi di sicurezza.
Colonne: "tilt" = inclinazione massima del bacino (gradi) dopo 1 s dal primo comando (prima c'e' l'assestamento); "sat" = la maggiore frazione di tempo
in cui un giunto sta al limite di coppia del modello, col nome del giunto; "clip" = bersagli tagliati dal livello di sicurezza (n. e sforamento massimo in rad);
"ritardo" = ritardo del comando realmente ottenuto (medio/massimo, ms); "peso" = peso del robot nel modello (N)."""
import json  # lettura dei log
import re  # ordinamento naturale delle etichette
import sys  # argomenti
from pathlib import Path  # percorsi

import numpy as np  # statistiche


def natural(label):  # ordine delle etichette: "base" per prima, poi per famiglia e valore numerico (cmd20 < cmd40 < cmd60)
    m = re.match(r"([a-z]+)([0-9.]*)", label)  # parte alfabetica e parte numerica
    fam, num = (m.group(1), float(m.group(2))) if m and m.group(2) else (label, 0.0)  # famiglia e valore
    return (0 if label == "base" else 1, fam, num)  # chiave di ordinamento


def row(path):  # riga di una prova
    d = json.loads((path / "sim_log.json").read_text())  # log del simulatore
    t = np.array(d["t"]); tilt = np.array(d["tilt"])  # tempi e inclinazioni
    late = t >= 1.0  # salto il primo secondo (assestamento)
    tilt_max = np.degrees(tilt[late].max()) if late.any() else float("nan")  # inclinazione massima
    fell = "CADE @%.1fs" % d["fell_at"] if d["fell_at"] is not None else "in piedi"  # esito
    tau = d.get("tau")  # statistiche di coppia (None nei log vecchi)
    sat = "-"  # frazione al limite
    if tau:  # se disponibili
        k = int(np.argmax(tau["sat_frac"]))  # giunto che sta di piu' al limite
        sat = "%4.1f%% %s" % (100 * tau["sat_frac"][k], tau["names"][k].replace("_joint", "")[:18]) if tau["sat_frac"][k] > 0 else "0"  # testo
    cs = path / "controller_stats.json"  # statistiche del controllore
    st = json.loads(cs.read_text()) if cs.exists() else {}  # lette se ci sono
    clip = "%d (%.3f)" % (st["n_clip"], st["max_overshoot_rad"]) if "n_clip" in st else "-"  # tagli di sicurezza
    cd = st.get("cmd_delay"); dly = "%.0f/%.0f" % (cd["mean_ms"], cd["max_ms"]) if cd and cd["mean_ms"] is not None else "-"  # ritardo ottenuto
    wd = "SI" if st.get("watchdog_tripped") else "no"  # il cane da guardia e' intervenuto?
    return (fell, tilt_max, sat, clip, dly, wd, d["weight_n"])  # campi


def main():  # tabella
    root = Path(sys.argv[1]); scens = sys.argv[2:] or ["A", "D"]  # cartella dei risultati, scenari
    for s in scens:  # per ogni scenario
        print("\nScenario %s" % s)  # titolo
        print("%-11s %-12s %7s  %-24s %-12s %-9s %-9s %6s" % ("prova", "esito", "tilt", "sat (max)", "clip (rad)", "ritardo", "watchdog", "peso"))  # intestazione
        for p in sorted((root / s).iterdir(), key=lambda q: natural(q.name)):  # una riga per cartella, in ordine
            if not (p / "sim_log.json").exists():  # prova non fatta
                continue  # salto
            f, tm, sat, clip, dly, wd, w = row(p)  # campi
            print("%-11s %-12s %6.1f° %-24s %-12s %-9s %-9s %6.1f" % (p.name, f, tm, sat, clip, dly, wd, w))  # riga


if __name__ == "__main__":  # eseguito come programma
    main()  # parte
