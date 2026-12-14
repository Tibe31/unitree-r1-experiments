"""Livello di SICUREZZA tra il controllore e i motori. Solo numpy: non conosce ne' MuJoCo ne' DDS, quindi vale identico sul robot vero.
Contiene tre difese indipendenti:
  1. TargetGuard: taglia ogni bersaglio di giunto dentro i limiti meccanici e (opzionale) ne limita la velocita' di variazione;
  2. Watchdog: segnala se lo stato del robot smette di arrivare da troppo tempo (rete caduta, processo bloccato);
  3. load_limits: legge i limiti dei giunti da un file generato dal modello (export_joint_limits.py), non scritti a mano.
Non sostituisce l'arresto di emergenza fisico del robot: e' solo una difesa software in piu'."""
import json  # lettura del file dei limiti
import time  # orologio monotono per il watchdog
from pathlib import Path  # percorsi

import numpy as np  # array dei limiti


def load_limits(path, joint_names):  # limiti dei giunti nell'ORDINE della policy: (lo, hi, coppia massima), array di float
    data = json.loads(Path(path).read_text())  # file {nome: {"range": [lo, hi], "torque": N*m}}
    lo = np.array([data[n]["range"][0] for n in joint_names], dtype=np.float64)  # limite inferiore di ogni giunto (rad)
    hi = np.array([data[n]["range"][1] for n in joint_names], dtype=np.float64)  # limite superiore (rad)
    tq = np.array([data[n]["torque"] for n in joint_names], dtype=np.float64)  # coppia massima ammessa dal modello (N*m)
    return lo, hi, tq  # tre array lunghi quanto i giunti


class TargetGuard:  # filtra il bersaglio di UN giunto alla volta, ricordando quello inviato l'ultima volta
    def __init__(self, lo, hi, dt, max_speed=None, margin=0.0):  # dt: secondi tra due invii; max_speed: rad/s (None = nessun limite)
        self.lo, self.hi = lo + margin, hi - margin  # limiti ristretti di `margin` rad (cuscinetto prima del fine corsa)
        self.max_step = None if max_speed is None else max_speed * dt  # variazione massima del bersaglio tra due invii (rad)
        self.last = np.full(len(lo), np.nan)  # ultimo bersaglio inviato per giunto (NaN = ancora nessuno)
        self.n_clip = 0  # quante volte un bersaglio e' stato tagliato ai limiti
        self.clip_by_joint = np.zeros(len(lo), dtype=int)  # idem, per giunto (per sapere QUALE giunto viene spinto oltre il fine corsa)
        self.n_rate = 0  # quante volte la variazione e' stata limitata
        self.max_overshoot = 0.0  # il massimo superamento dei limiti visto (rad): dice QUANTO la policy chiede oltre il fine corsa

    def filter(self, i, q):  # i = posizione del giunto nell'ordine della policy, q = bersaglio richiesto (rad); ritorna quello da inviare
        out = q  # parto dal valore richiesto
        if q < self.lo[i] or q > self.hi[i]:  # fuori dai limiti?
            self.n_clip += 1  # lo conto
            self.clip_by_joint[i] += 1  # e lo attribuisco al giunto
            self.max_overshoot = max(self.max_overshoot, self.lo[i] - q, q - self.hi[i])  # di quanto sfora
            out = min(max(q, self.lo[i]), self.hi[i])  # lo riporto dentro
        if self.max_step is not None and not np.isnan(self.last[i]):  # limite di velocita' attivo e c'e' un invio precedente
            delta = out - self.last[i]  # variazione richiesta
            if abs(delta) > self.max_step:  # troppo veloce
                self.n_rate += 1  # lo conto
                out = self.last[i] + np.sign(delta) * self.max_step  # avanzo solo di un passo massimo
        self.last[i] = out  # ricordo cosa ho inviato
        return float(out)  # valore sicuro


class Watchdog:  # "cane da guardia": chiede se l'ultimo dato e' troppo vecchio
    def __init__(self, timeout_s, clock=time.monotonic):  # timeout_s: eta' massima accettata dell'ultimo stato (s)
        self.timeout = timeout_s  # soglia
        self.clock = clock  # orologio monotono (non salta se si cambia l'ora del sistema)
        self.last = None  # istante dell'ultimo dato (None = ancora nessuno)
        self.max_age = 0.0  # la massima eta' vista (s): serve a scegliere una soglia sensata sul robot vero

    def feed(self):  # da chiamare ogni volta che arriva uno stato nuovo
        self.last = self.clock()  # ricordo quando

    def age(self):  # quanto e' vecchio l'ultimo dato (s); 0 se non e' mai arrivato niente (non si puo' giudicare)
        return 0.0 if self.last is None else self.clock() - self.last  # differenza di orologio

    def expired(self):  # True se l'ultimo dato e' piu' vecchio della soglia
        a = self.age()  # eta' attuale
        self.max_age = max(self.max_age, a)  # aggiorno il massimo
        return a > self.timeout  # confronto con la soglia
