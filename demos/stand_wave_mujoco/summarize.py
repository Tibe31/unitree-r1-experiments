"""Legge i sim_log.json di tutte le ripetizioni e stampa, per prova, caduta, inclinazione e spostamento del bacino in tre finestre:
prima del saluto (assestamento), durante il saluto, dopo. Nella prova A (senza saluto) le finestre sono quelle nominali delle altre prove."""
import json  # lettura dei log
import sys  # argomenti
from pathlib import Path  # percorsi

import numpy as np  # statistiche

STAND_TIME, WAVE_START, WAVE_TOTAL = 0.0, 5.0, 4.6  # s: rampa iniziale, inizio del saluto dopo l'avvio della policy, durata del saluto


def window(t, a, b):  # indici dei campioni con a <= t < b
    return (t >= a) & (t < b)  # maschera booleana


def analyse(path):  # analizza una ripetizione
    d = json.loads(path.read_text())  # carico il log
    t = np.array(d["t"])  # tempi dal primo comando
    if len(t) == 0:  # log vuoto (la prova non e' partita)
        return None  # niente da dire
    tilt, x, y, z = (np.array(d[k]) for k in ("tilt", "x", "y", "z"))  # serie temporali
    wave = np.array(d["wave"])  # 1 mentre il saluto e' comandato
    p0 = STAND_TIME  # inizio della policy (nominale)
    w0 = p0 + WAVE_START  # inizio nominale del saluto
    if wave.any():  # se il saluto c'e' stato, uso l'istante vero del marcatore
        w0 = float(t[np.argmax(wave > 0)])  # primo campione con il marcatore
    w1 = w0 + WAVE_TOTAL  # fine del saluto
    pre, dur, post = window(t, w0 - 2.0, w0), window(t, w0, w1), window(t, w1, w1 + 3.0)  # finestre: 2 s prima, durante, 3 s dopo

    def mx(m):  # massimo dell'inclinazione nella finestra (gradi), NaN se vuota
        return float(np.degrees(tilt[m].max())) if m.any() else float("nan")  # converto in gradi

    def drift(m):  # spostamento orizzontale del bacino fra primo e ultimo campione della finestra (m)
        return float(np.hypot(x[m][-1] - x[m][0], y[m][-1] - y[m][0])) if m.sum() > 1 else float("nan")  # distanza euclidea

    both = (np.array(d["cl"]) > 0) & (np.array(d["cr"]) > 0)  # campioni con ENTRAMBI i piedi a contatto con il pavimento
    feet2 = 100.0 * float(both[dur].mean()) if dur.any() else float("nan")  # % di tempo con due piedi a terra durante il saluto
    other = int(np.array(d["c_other"]).max())  # massimo numero di contatti con il pavimento di parti che non sono piedi
    return {"feet2": feet2, "other": other, "fell": d["fell_at"], "tilt_pre": mx(pre), "tilt_dur": mx(dur), "tilt_post": mx(post),
            "drift_dur": drift(dur), "z_min": float(z[t > p0].min()) if (t > p0).any() else float("nan"),
            "rsp_min": float(np.min(d["rsp"])), "w0": w0, "T": float(t[-1])}  # riepilogo della ripetizione


def main():  # tabella finale
    root = Path(sys.argv[1])  # cartella dei risultati
    names = sys.argv[2:] or ["A", "B", "C"]  # prove da riassumere
    print("%-6s %-4s %-9s %8s %8s %8s %10s %7s %8s %9s %7s" % ("prova", "rip", "caduto", "tilt pre", "tilt sal", "tilt dopo", "sposta (m)", "z min", "spalla", "2 piedi%", "altri"))  # intestazione
    for s in names:  # per ogni prova
        for f in sorted((root / s).glob("*/sim_log.json"), key=lambda p: int(p.parent.name)):  # per ogni ripetizione
            r = analyse(f)  # la analizzo
            if r is None:  # nessun dato
                print("%-6s %-4s (nessun dato)" % (s, f.parent.name)); continue  # lo dico
            fell = "SI @%.1fs" % r["fell"] if r["fell"] is not None else "no"  # caduta e istante
            print("%-6s %-4s %-9s %7.1f° %7.1f° %8.1f° %10.3f %7.3f %8.2f %8.0f%% %7d" % (s, f.parent.name, fell, r["tilt_pre"], r["tilt_dur"], r["tilt_post"], r["drift_dur"], r["z_min"], r["rsp_min"], r["feet2"], r["other"]))  # una riga


if __name__ == "__main__":  # eseguito come programma
    main()  # parte
