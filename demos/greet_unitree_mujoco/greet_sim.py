#!/usr/bin/env python3
"""Simulatore dell'esperimento "saluta la persona" dentro l'architettura di unitree_mujoco (DDS).

Riusa SENZA modificarli `config.py` e `UnitreeSdk2Bridge` di ~/workspace/unitree_mujoco/simulate_python
(stessi topic `rt/lowstate`, `rt/lowcmd`, `rt/sportmodestate`, dominio 1, interfaccia `lo`), ma carica una scena costruita
in memoria da `scene_builder.py` (questa cartella): robot sospeso (bacino fisso), camera sulla testa e una persona.

In piu' fa due cose che il simulatore originale non fa:
  - pubblica le immagini della camera simulata (JPEG, 10 Hz) sull'argomento `rt/head_camera/jpeg` (nostro: l'argomento
    della camera vera non e' noto);
  - muove la persona (corpo `mocap`): parte `--person-delay` secondi (di simulazione) dopo il PRIMO `LowCmd` ricevuto,
    cosi' il tempo di avvio del controllore non conta.

Va lanciato con l'ambiente di unitree_sdk2_python (ha unitree_sdk2py e pygame). Il controllore e' un altro processo.
"""
import argparse  # lettura delle opzioni da riga di comando (--scenario, --duration, ...)
import json  # scrittura del log finale in formato JSON
import os  # os._exit per chiudere il processo anche se restano thread DDS attivi
import sys  # sys.path: dove Python cerca i moduli da importare
import threading  # thread: simulazione, camera e finestra girano in parallelo
import time  # orologio reale e pause
from pathlib import Path  # percorsi di file in modo portabile

import cv2  # OpenCV: conversione colori e compressione JPEG
import mujoco  # il motore fisico
import numpy as np  # calcolo numerico su vettori e matrici

HERE = Path(__file__).resolve().parent  # cartella che contiene questo file (percorso assoluto)
# Aggiungo in testa al percorso di ricerca le cartelle da cui importare; l'ultima inserita finisce per prima:
sys.path.insert(0, str(Path.home() / "workspace/unitree_mujoco/simulate_python"))  # config.py e bridge originali di Unitree
sys.path.insert(0, str(HERE))  # scene_builder.py e camera_msg.py (questa cartella): hanno la precedenza

import config  # noqa: E402  (di unitree_mujoco: DOMAIN_ID, INTERFACE, SIMULATE_DT, VIEWER_DT, ...)
from unitree_sdk2py.core.channel import ChannelFactoryInitialize, ChannelPublisher  # noqa: E402  (DDS: avvio e pubblicazione)
from unitree_sdk2py_bridge import UnitreeSdk2Bridge  # noqa: E402  (di unitree_mujoco: collega MuJoCo ai topic DDS)

import scene_builder as sb  # noqa: E402  (costruisce robot + camera + persona con MjSpec)
from camera_msg import CameraImage_, TOPIC_CAMERA  # noqa: E402  (il nostro messaggio immagine e il suo topic)

DETECT_HZ = 10.0  # frequenza di pubblicazione delle immagini (10 al secondo)
JPEG_QUALITY = 90  # qualita' JPEG da 0 a 100 (90 = poca perdita)
WALK_SPEED = 0.8  # velocita' della persona in m/s
START_Y = -3.5  # posizione laterale (asse y, m) da cui parte la persona: fuori dal campo visivo, a sinistra


class Bridge(UnitreeSdk2Bridge):  # sottoclasse del bridge di Unitree: ne eredita tutto
    """Il bridge originale, piu' la registrazione del tempo del primo comando."""
    first_cmd_sim = None  # tempo di simulazione del primo LowCmd ricevuto (None finche' non ne arriva uno)
    n_cmd = 0  # contatore dei LowCmd ricevuti

    def LowCmdHandler(self, msg):  # il bridge chiama questo metodo a ogni LowCmd letto da DDS
        if self.first_cmd_sim is None:  # se e' il primo comando...
            self.first_cmd_sim = float(self.mj_data.time)  # ...ricordo il tempo di simulazione di questo istante
        self.n_cmd += 1  # conto il messaggio
        super().LowCmdHandler(msg)  # poi eseguo il comportamento originale (calcolo delle coppie dai comandi)


def person_y(tp):  # posizione laterale (y) della persona, in funzione del tempo tp dalla partenza
    return min(0.0, START_Y + WALK_SPEED * max(0.0, tp))  # parte da -3,5 m, avanza a 0,8 m/s, si ferma a y=0 (davanti al robot)


def project(data, cam_id, p, h=sb.IMG_H, w=sb.IMG_W):  # proietta il punto 3D p (mondo) nei pixel dell'immagine della camera
    f = (h / 2) / np.tan(np.radians(sb.HEAD_CAM_FOVY) / 2)  # lunghezza focale in pixel, ricavata dall'angolo di campo verticale
    # porto p nel sistema della camera: trasposta della rotazione della camera per (p - posizione della camera)
    pc = data.cam_xmat[cam_id].reshape(3, 3).T @ (p - data.cam_xpos[cam_id])
    if -pc[2] <= 0.05:  # in MuJoCo la camera guarda lungo -z: se il punto non e' davanti (o e' troppo vicino) non e' visibile
        return None  # punto non proiettabile
    return (w / 2 + f * pc[0] / -pc[2], h / 2 - f * pc[1] / -pc[2])  # pixel (colonna, riga) col modello a foro stenopeico


def body_axis_in_frame(data, cam_id, root):  # True se testa, busto e piedi della persona sono tutti dentro l'immagine
    for dz in (1.65, 0.9, 0.05):  # altezze da terra: testa, centro del corpo, piedi
        uv = project(data, cam_id, root + np.array([0, 0, dz]))  # pixel del punto sull'asse verticale della persona
        if uv is None or not (0 <= uv[0] < sb.IMG_W and 0 <= uv[1] < sb.IMG_H):  # dietro la camera o fuori dai bordi
            return False  # basta un punto fuori campo per dire "non e' tutta in campo"
    return True  # tutti e tre i punti sono dentro l'immagine


def main():  # tutto il programma
    ap = argparse.ArgumentParser()  # creo il lettore delle opzioni
    ap.add_argument("--scenario", default="persona", help="persona | manichino | vuota | oggetti")  # quale scena costruire
    ap.add_argument("--duration", type=float, default=24.0, help="secondi di simulazione dopo il primo LowCmd")  # durata
    ap.add_argument("--person-delay", type=float, default=6.0, help="la persona parte N s (simulati) dopo il primo LowCmd")  # ritardo partenza
    ap.add_argument("--distance", type=float, default=sb.PERSON_DIST)  # distanza della persona davanti al robot (m)
    ap.add_argument("--max-wait", type=float, default=90.0, help="s reali di attesa del controllore, poi si esce")  # timeout
    ap.add_argument("--viewer", action="store_true", help="apre anche la finestra di MuJoCo")  # flag: senza valore, vale True se presente
    ap.add_argument("--out", default=str(HERE / "out" / "prova"))  # cartella dove scrivere log e immagini
    args = ap.parse_args()  # leggo davvero la riga di comando
    Path(args.out).mkdir(parents=True, exist_ok=True)  # creo la cartella di uscita se non esiste

    sb.PERSON_DIST = args.distance  # passo la distanza scelta al costruttore di scena (variabile globale del modulo)
    model, data = sb.build(args.scenario)  # costruisco modello e dati MuJoCo per lo scenario scelto
    model.opt.timestep = config.SIMULATE_DT  # stesso passo di simulazione di unitree_mujoco (0,005 s)
    has_person = args.scenario in ("persona", "manichino")  # True solo negli scenari in cui la persona si muove
    if has_person:  # se c'e' una persona...
        data.mocap_pos[0] = [args.distance, START_Y, 0.0]  # ...la metto nel punto di partenza (corpo "mocap": posizione imposta da noi)
    mujoco.mj_forward(model, data)  # calcolo posizioni derivate (cinematica) dello stato iniziale

    locker = threading.Lock()  # lucchetto: un solo thread alla volta tocca `data` (la fisica e la camera lo condividono)
    done = threading.Event()  # segnale "la simulazione e' finita" su cui il programma principale aspetta
    state = {"running": True}  # bandierina condivisa fra thread: False = tutti devono fermarsi
    # dizionario dei risultati che scriveremo in sim_log.json:
    log = {"scenario": args.scenario, "distance": args.distance, "person_delay": args.person_delay, "duration": args.duration,
           "timestep": model.opt.timestep, "gt_in_frame_rel": None, "arm_raised_rel": [], "max_wrist_above_shoulder": 0.0,
           "images_published": 0, "render_encode_ms": [], "sim_wall_s": None, "n_lowcmd": 0, "first_cmd_sim": None}

    print("[sim] ChannelFactoryInitialize(%s, %s)" % (config.DOMAIN_ID, config.INTERFACE), flush=True)  # traccia: dominio e interfaccia DDS
    ChannelFactoryInitialize(config.DOMAIN_ID, config.INTERFACE)  # avvio DDS (dominio 1, interfaccia "lo") come unitree_mujoco
    bridge = Bridge(model, data)  # crea il bridge: da ora legge rt/lowcmd e pubblica rt/lowstate e rt/sportmodestate
    cam_pub = ChannelPublisher(TOPIC_CAMERA, CameraImage_)  # editore del nostro argomento immagini
    cam_pub.Init()  # lo attivo

    head_id = model.camera("head_cam").id  # indice numerico della camera sulla testa
    wrist_id = model.body("right_wrist_roll_link").id  # indice del corpo "polso destro"
    shoulder_id = model.body("right_shoulder_pitch_link").id  # indice del corpo "spalla destra"

    viewer = None  # per ora nessuna finestra
    if args.viewer:  # se richiesta...
        import mujoco.viewer as mjv  # ...importo il visualizzatore (con alias, per non oscurare il nome `mujoco`)
        viewer = mjv.launch_passive(model, data)  # apro la finestra "passiva": la aggiorniamo noi con viewer.sync()

    def sim_loop():  # THREAD 1: fa avanzare la fisica in tempo reale
        was_up = False  # il braccio e' attualmente considerato "alzato"? (serve per l'isteresi)
        t_wall0 = time.perf_counter()  # orologio reale di partenza
        while state["running"]:  # finche' nessuno chiede di fermarsi
            step_start = time.perf_counter()  # inizio di questo passo, per poi dormire il tempo che avanza
            with locker:  # sezione protetta: la camera non puo' leggere `data` a meta' passo
                t = data.time  # tempo di simulazione attuale
                fc = bridge.first_cmd_sim  # tempo del primo LowCmd (None se non e' ancora arrivato)
                if has_person:  # se c'e' una persona da muovere
                    tp = (t - fc - args.person_delay) if fc is not None else -1.0  # tempo dalla sua partenza (negativo = non ancora)
                    data.mocap_pos[0] = [args.distance, person_y(tp), 0.0]  # imposto la posizione della persona
                mujoco.mj_step(model, data)  # UN passo di fisica (0,005 s): usa i comandi arrivati dal controllore
                if fc is not None:  # solo dopo che il controllore si e' fatto vivo
                    up = float(data.xpos[wrist_id][2] - data.xpos[shoulder_id][2])  # quota del polso sopra la spalla (m)
                    log["max_wrist_above_shoulder"] = max(log["max_wrist_above_shoulder"], up)  # tengo il massimo raggiunto
                    if up > 0.05 and not was_up:  # braccio alzato (con isteresi: il polso oscilla durante il saluto)
                        log["arm_raised_rel"].append(round(t - fc, 2))  # annoto l'istante (relativo al primo LowCmd)
                        was_up = True  # da ora e' "alzato": non lo conto di nuovo finche' non scende
                    elif up < -0.05:  # polso piu' di 5 cm sotto la spalla...
                        was_up = False  # ...riarmo il rilevamento (isteresi: soglia di salita +5 cm, di discesa -5 cm)
                    if t - fc >= args.duration:  # trascorsa la durata richiesta dopo il primo comando
                        state["running"] = False  # chiedo a tutti i thread di fermarsi
                elif time.perf_counter() - t_wall0 > args.max_wait:  # nessun comando e' arrivato entro il timeout
                    print("[sim] nessun LowCmd entro %.0f s: esco" % args.max_wait, flush=True)  # lo dico
                    state["running"] = False  # e mi fermo
            sleep = model.opt.timestep - (time.perf_counter() - step_start)  # tempo avanzato rispetto ai 5 ms di un passo
            if sleep > 0:  # se il calcolo e' stato piu' veloce del tempo reale...
                time.sleep(sleep)  # ...aspetto, cosi' la simulazione va a velocita' reale (non piu' veloce)
        log["sim_wall_s"] = round(time.perf_counter() - t_wall0, 1)  # secondi reali impiegati in tutto
        done.set()  # avviso il programma principale che abbiamo finito

    def camera_loop():  # THREAD 2: scatta, comprime e pubblica un'immagine ogni 0,1 s
        renderer = mujoco.Renderer(model, sb.IMG_H, sb.IMG_W)  # creato in QUESTO thread (contesto OpenGL)
        cdata = mujoco.MjData(model)  # dati privati: una COPIA dello stato, cosi' il rendering non blocca la fisica
        period = 1.0 / DETECT_HZ  # 0,1 s tra un'immagine e l'altra
        nxt = time.perf_counter()  # istante programmato dell'immagine successiva
        while state["running"]:  # finche' la simulazione gira
            nxt += period  # programmo il prossimo scatto
            t0 = time.perf_counter()  # per misurare quanto dura render + compressione
            with locker:  # protetto: fotografo lo stato mentre la fisica e' ferma
                mujoco.mj_copyData(cdata, model, data)  # copio lo stato corrente in cdata
                fc = bridge.first_cmd_sim  # leggo anche il tempo del primo comando
            mujoco.mj_forward(model, cdata)  # ricalcolo posizioni derivate sulla copia (serve al rendering)
            # verita' a terra: la prima volta che testa, busto e piedi della persona sono tutti in campo
            if has_person and fc is not None and log["gt_in_frame_rel"] is None and body_axis_in_frame(
                    cdata, head_id, np.array(cdata.mocap_pos[0], dtype=float)):
                log["gt_in_frame_rel"] = round(float(cdata.time - fc), 2)  # ne annoto l'istante (relativo al primo LowCmd)
            renderer.update_scene(cdata, camera="head_cam")  # imposto la scena vista dalla camera sulla testa
            bgr = cv2.cvtColor(renderer.render(), cv2.COLOR_RGB2BGR)  # disegno l'immagine (RGB) e la converto in BGR (ordine di OpenCV)
            _, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])  # comprimo in JPEG
            # pubblico: tempo di simulazione, orologio reale, dimensioni e i byte JPEG come lista di interi
            cam_pub.Write(CameraImage_(stamp=float(cdata.time), wall=time.time(), width=sb.IMG_W, height=sb.IMG_H,
                                       jpeg=list(buf.tobytes())))
            log["images_published"] += 1  # conto le immagini inviate
            log["render_encode_ms"].append((time.perf_counter() - t0) * 1000)  # tempo di render + JPEG in millisecondi
            if len(log["arm_raised_rel"]) > 0 and not state.get("snap"):  # vista di dettaglio, solo per controllare a occhio
                state["snap"] = True  # lo faccio una volta sola
                renderer.update_scene(cdata, camera="closeup")  # cambio inquadratura: primo piano del braccio
                # salvo l'immagine su file (non viene pubblicata su DDS)
                cv2.imwrite(str(Path(args.out) / "3_braccio_alzato.png"), cv2.cvtColor(renderer.render(), cv2.COLOR_RGB2BGR))
            time.sleep(max(0.0, nxt - time.perf_counter()))  # aspetto fino al prossimo scatto (mai tempi negativi)
        renderer.close()  # a fine corsa libero il contesto grafico (solo dopo l'ultima immagine)

    def viewer_loop():  # THREAD 3 (solo con --viewer): tiene aggiornata la finestra
        while state["running"] and viewer.is_running():  # finche' si simula e la finestra non e' chiusa
            with locker:  # protetto: la finestra legge `data`
                viewer.sync()  # copia lo stato corrente nella finestra
            time.sleep(config.VIEWER_DT)  # pausa tra due aggiornamenti
        state["running"] = False  # se l'utente chiude la finestra, ferma tutto

    threads = [threading.Thread(target=sim_loop, daemon=True), threading.Thread(target=camera_loop, daemon=True)]  # i due thread base (daemon = non bloccano l'uscita)
    if viewer is not None:  # se c'e' la finestra...
        threads.append(threading.Thread(target=viewer_loop, daemon=True))  # ...aggiungo il suo thread
    for th in threads:  # per ciascun thread...
        th.start()  # ...lo avvio
    print("[sim] scenario=%s pronto: aspetto il controllore (primo LowCmd)" % args.scenario, flush=True)  # messaggio per l'utente
    done.wait()  # il programma principale dorme finche' sim_loop non chiama done.set()
    time.sleep(0.5)  # breve pausa: lascia finire l'ultima immagine in corso

    ms = log.pop("render_encode_ms")  # tolgo la lista dei tempi dal log (non la scrivo intera)
    log["render_encode_ms_mediana"] = round(float(np.median(ms)), 1) if ms else None  # ne tengo la mediana
    log["n_lowcmd"] = bridge.n_cmd  # quanti LowCmd sono arrivati in tutto
    log["first_cmd_sim"] = bridge.first_cmd_sim  # tempo di simulazione del primo
    log["max_wrist_above_shoulder"] = round(log["max_wrist_above_shoulder"], 3)  # arrotondo a 1 mm
    (Path(args.out) / "sim_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1))  # scrivo il log su file
    print("[sim] fine:", json.dumps(log, ensure_ascii=False), flush=True)  # e lo stampo
    os._exit(0)  # i thread DDS non si fermano da soli: esco subito, senza aspettarli


if __name__ == "__main__":  # vero solo se il file e' lanciato direttamente (non importato)
    main()  # avvio il programma
