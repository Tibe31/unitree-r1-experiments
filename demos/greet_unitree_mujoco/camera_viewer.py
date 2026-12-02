#!/usr/bin/env python3
"""Finestrina che mostra cosa vede la camera del robot e cosa riconosce YOLO.

Si sottoscrive all'argomento DDS delle immagini ANNOTATE (`rt/head_camera/annotated`, scritte dal controllore: riquadri verdi =
persone valide, arancioni = scartate dal filtro, riga di stato in alto) oppure, con `--raw`, a quelle grezze del simulatore.
Non parla con i motori e non influenza l'esperimento: e' solo un osservatore. Funzionerebbe uguale col robot vero, se
pubblicasse le immagini sullo stesso argomento.

La finestra e' disegnata con pygame (come quella del simulatore di unitree_mujoco), NON con cv2.imshow: l'OpenCV di pip usa Qt,
che in questo WSL non parte perche' mancano le librerie di sistema libSM e libICE.

Va lanciato con l'ambiente di unitree_sdk2_python (ha pygame e opencv). Si chiude con `q` o `Esc`, con la X della finestra,
oppure da solo quando le immagini finiscono.
"""
import argparse  # opzioni da riga di comando
import os  # os._exit per chiudere anche con i thread DDS attivi
import sys  # sys.path per importare camera_msg
import time  # orologio reale
from pathlib import Path  # percorsi di file

import cv2  # solo decodifica JPEG e scrittura/disegno sull'immagine
import numpy as np  # buffer di byte per la decodifica

HERE = Path(__file__).resolve().parent  # cartella di questo file
sys.path.insert(0, str(HERE))  # per importare camera_msg

from unitree_sdk2py.core.channel import ChannelFactoryInitialize, ChannelSubscriber  # noqa: E402  (DDS)

from camera_msg import CameraImage_, TOPIC_ANNOTATED, TOPIC_CAMERA  # noqa: E402  (messaggio e nomi degli argomenti)

WINDOW = "Camera del robot (q = chiudi)"  # titolo della finestra


def main():  # punto d'ingresso
    ap = argparse.ArgumentParser()  # lettore delle opzioni
    ap.add_argument("--raw", action="store_true", help="mostra le immagini grezze del simulatore (senza riquadri)")  # quale argomento ascoltare
    ap.add_argument("--domain", type=int, default=1, help="dominio DDS (1 = unitree_mujoco)")  # dominio DDS
    ap.add_argument("--iface", default="lo", help="interfaccia di rete DDS (lo = stesso computer)")  # interfaccia di rete
    ap.add_argument("--idle-exit", type=float, default=6.0, help="s senza immagini prima di chiudere (0 = mai)")  # chiusura automatica
    ap.add_argument("--save-dir", default=None, help="se indicato, salva qui un fotogramma ogni --save-every (per verifiche senza guardare)")  # salvataggio
    ap.add_argument("--save-every", type=int, default=10, help="salva un fotogramma ogni N ricevuti")  # frequenza di salvataggio
    ap.add_argument("--no-window", action="store_true", help="non apre la finestra (utile solo con --save-dir)")  # modalita' senza finestra
    args = ap.parse_args()  # leggo la riga di comando
    if args.save_dir:  # se si salva...
        Path(args.save_dir).mkdir(parents=True, exist_ok=True)  # ...creo la cartella

    latest = {"msg": None, "n": 0, "t": None}  # ultima immagine ricevuta, quante, e quando (orologio reale)

    def on_image(msg):  # chiamata dal thread DDS a ogni immagine: tengo solo l'ultima, il disegno lo fa il thread principale
        latest["msg"] = msg  # sostituisco la precedente
        latest["n"] += 1  # conto
        latest["t"] = time.time()  # ricordo quando e' arrivata

    ChannelFactoryInitialize(args.domain, args.iface)  # avvio DDS sullo stesso dominio e interfaccia del simulatore
    topic = TOPIC_CAMERA if args.raw else TOPIC_ANNOTATED  # argomento da ascoltare
    ChannelSubscriber(topic, CameraImage_).Init(on_image, 2)  # sottoscrizione (coda 2)
    print("[viewer] in ascolto su %s" % topic, flush=True)  # messaggio per l'utente

    pg = None  # modulo pygame (solo se serve la finestra)
    screen = None  # superficie della finestra, creata alla prima immagine (ne serve la dimensione)
    clock = None  # per limitare il ciclo a circa 60 aggiornamenti al secondo
    if not args.no_window:  # se serve la finestra...
        import pygame as pg  # ...importo pygame qui, cosi' --no-window non lo richiede
        pg.init()  # inizializzo pygame
        clock = pg.time.Clock()  # orologio per il limite di frequenza

    shown = 0  # ultimo numero d'ordine mostrato (per non ridisegnare la stessa immagine)
    quit_requested = False  # diventa True con q, Esc o chiusura della finestra
    while not quit_requested:  # ciclo principale
        msg = latest["msg"]  # ultima immagine ricevuta
        if msg is not None and latest["n"] != shown:  # se e' nuova...
            shown = latest["n"]  # ...la segno come mostrata
            img = cv2.imdecode(np.frombuffer(bytes(msg.jpeg), np.uint8), cv2.IMREAD_COLOR)  # da byte JPEG a immagine BGR
            delay_ms = (time.time() - msg.wall) * 1000  # ritardo dall'istante di scatto del simulatore a ora
            cv2.putText(img, "t_sim %.1f s | ritardo %.0f ms" % (msg.stamp, delay_ms), (6, img.shape[0] - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)  # in basso: tempo simulato e ritardo totale
            if args.save_dir and shown % args.save_every == 0:  # se richiesto e' il fotogramma giusto...
                cv2.imwrite(str(Path(args.save_dir) / ("viewer_%04d.png" % shown)), img)  # ...salvo su file
            if pg is not None:  # se c'e' la finestra...
                h, w = img.shape[:2]  # dimensioni dell'immagine
                if screen is None:  # prima immagine: ora so che dimensione deve avere la finestra
                    screen = pg.display.set_mode((w, h))  # creo la finestra
                    pg.display.set_caption(WINDOW)  # le do il titolo
                    print("[viewer] finestra %dx%d aperta (driver grafico: %s)" % (w, h, pg.display.get_driver()), flush=True)  # prova nel log
                rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)  # pygame vuole RGB, OpenCV da' BGR
                screen.blit(pg.image.frombuffer(rgb.tobytes(), (w, h), "RGB"), (0, 0))  # copio l'immagine nella finestra
                pg.display.flip()  # mostro quello che ho disegnato
        if pg is not None:  # gestione della finestra
            for ev in pg.event.get():  # tutti gli eventi (tasti, chiusura) accumulati
                if ev.type == pg.QUIT or (ev.type == pg.KEYDOWN and ev.key in (pg.K_q, pg.K_ESCAPE)):  # X, q oppure Esc
                    quit_requested = True  # chiudo
            clock.tick(60)  # attendo il resto di 1/60 s
        else:  # senza finestra
            time.sleep(0.015)  # pausa breve, per non occupare la CPU
        if args.idle_exit and latest["t"] is not None and time.time() - latest["t"] > args.idle_exit:  # le immagini sono finite
            quit_requested = True  # chiudo
    print("[viewer] fine: %d immagini ricevute" % latest["n"], flush=True)  # riepilogo
    os._exit(0)  # i thread DDS non si fermano da soli


if __name__ == "__main__":  # solo se lanciato direttamente
    main()  # avvio
