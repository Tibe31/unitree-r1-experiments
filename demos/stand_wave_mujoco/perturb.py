"""Perturbazioni SOLO PER TEST (ritardi). Solo libreria standard: non conosce ne' MuJoCo ne' DDS.
Il ritardo e' misurato con l'OROLOGIO (time.monotonic), non contando i cicli: un elemento esce quando e' "vecchio" di almeno `delay_s`.
Cosi' vale anche quando i messaggi arrivano a una frequenza diversa da quella del simulatore (come potrebbe succedere sul robot vero).
Con ritardo 0 tutto viene saltato: nessun effetto sul programma normale."""
import collections  # coda a due estremita'
import copy  # copia profonda dei messaggi (il controllore li modifica sul posto a ogni ciclo)
import time  # orologio monotono


class DelayLine:  # coda che restituisce l'elemento piu' RECENTE tra quelli vecchi almeno delay_s
    def __init__(self, delay_s, clock=time.monotonic):  # delay_s: ritardo voluto (s)
        self.delay = delay_s  # ritardo
        self.clock = clock  # orologio
        self.q = collections.deque()  # coppie (istante di ingresso, elemento), dalla piu' vecchia
        self.n = 0  # quanti elementi sono usciti
        self.sum_age = 0.0  # somma delle eta' all'uscita (per la media)
        self.max_age = 0.0  # eta' massima all'uscita: il ritardo REALMENTE ottenuto (>= quello voluto, per via dei cicli discreti)

    def push(self, item):  # metto un elemento in coda, con l'istante di ingresso
        self.q.append((self.clock(), item))  # (ora, elemento)

    def ready(self):  # ritorna l'elemento da usare adesso, oppure None se nessuno e' ancora abbastanza vecchio
        limit = self.clock() - self.delay  # un elemento e' pronto se e' entrato prima di questo istante
        while len(self.q) > 1 and self.q[1][0] <= limit:  # se anche il SUCCESSIVO e' pronto, il primo e' superato...
            self.q.popleft()  # ...lo butto: voglio il piu' recente tra i pronti
        if self.q and self.q[0][0] <= limit:  # il primo e' pronto?
            t, item = self.q[0]  # lo leggo (resta in coda: se nessuno piu' nuovo e' pronto, si riusa lo stesso)
            age = self.clock() - t  # quanto e' vecchio adesso
            self.n += 1  # statistiche
            self.sum_age += age
            self.max_age = max(self.max_age, age)
            return item  # eccolo
        return None  # niente di pronto

    def stats(self):  # riepilogo del ritardo ottenuto, in millisecondi
        return {"wanted_ms": self.delay * 1000, "mean_ms": 1000 * self.sum_age / self.n if self.n else None, "max_ms": 1000 * self.max_age, "n": self.n}


class DelayedPublisher:  # avvolge un editore DDS: ogni messaggio parte con `delay_s` di ritardo
    def __init__(self, pub, delay_s):  # pub: l'editore vero (ha un metodo Write)
        self.pub = pub  # editore avvolto
        self.line = DelayLine(delay_s)  # la coda dei messaggi

    def Write(self, msg):  # stesso nome del metodo originale, cosi' il resto del codice non cambia
        self.line.push(copy.deepcopy(msg))  # copio il messaggio: il controllore lo riscrive subito dopo
        out = self.line.ready()  # c'e' un messaggio abbastanza vecchio?
        if out is not None:  # si'
            self.pub.Write(out)  # lo pubblico davvero
