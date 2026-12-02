#!/usr/bin/env python3
"""Controllore dell'esperimento "saluta la persona": un processo che parla con il simulatore SOLO via DDS.

  - ascolta `rt/lowstate` (stato dei giunti) e `rt/head_camera/jpeg` (immagini della camera simulata);
  - un thread di PERCEZIONE: decodifica il JPEG, YOLO (solo "person"), macchina a stati (3 rilevamenti consecutivi,
    una sola volta per presenza, ri-armo dopo 1,5 s senza persona);
  - un thread di CONTROLLO a 200 Hz pubblica `rt/lowcmd` con TUTTI i giunti: posa di default (gambe, braccio sinistro...)
    e, durante il saluto, il braccio destro sulla traiettoria di `arm_wave.wave_pose`.
    Deve essere l'unico a pubblicare `rt/lowcmd`: il bridge calcola la coppia dall'ultimo messaggio ricevuto, che contiene
    tutti i motori.

Va lanciato con l'ambiente `.venv` del progetto (ultralytics + unitree_sdk2py). Termina da solo quando le immagini finiscono.
"""
import argparse  # opzioni da riga di comando
import json  # scrittura del log finale
import os  # os._exit per chiudere il processo
import queue  # coda thread-safe fra il thread DDS e il thread di percezione
import sys  # sys.path per gli import
import time  # orologio reale
from pathlib import Path  # percorsi di file

import cv2  # decodifica JPEG e salvataggio immagini
import numpy as np  # array numerici
import onnxruntime as ort  # serve solo per leggere i METADATI dell'ONNX (nomi giunti, posa, guadagni)
from ultralytics import YOLO  # il rilevatore di oggetti

HERE = Path(__file__).resolve().parent  # cartella di questo file
sys.path.insert(0, str(HERE))  # per importare arm_wave e camera_msg (questa cartella)

from unitree_sdk2py.core.channel import ChannelFactoryInitialize, ChannelPublisher, ChannelSubscriber  # noqa: E402  (DDS)
from unitree_sdk2py.idl.default import unitree_hg_msg_dds__LowCmd_  # noqa: E402  (crea un LowCmd vuoto)
from unitree_sdk2py.idl.unitree_hg.msg.dds_ import LowCmd_, LowState_  # noqa: E402  (tipi dei messaggi dell'R1)
from unitree_sdk2py.utils.crc import CRC  # noqa: E402  (checksum richiesto dai comandi)
from unitree_sdk2py.utils.thread import RecurrentThread  # noqa: E402  (esegue una funzione a intervalli regolari)

import arm_wave  # noqa: E402  (smoothstep, wave_pose, WAVE_TOTAL: la traiettoria del saluto)
from camera_msg import CameraImage_, TOPIC_ANNOTATED, TOPIC_CAMERA  # noqa: E402  (il nostro messaggio immagine e i due argomenti)

POLICY = HERE / "data" / "r1_policy_lungo1.onnx"  # copia dell'ONNX della policy (run lungo1): ne usiamo solo i metadati (nomi giunti, posa, guadagni)

# Nome del giunto -> indice nel messaggio LowCmd/LowState (come r1_velocity_policy_controller.py)
JOINT_TO_IDL = {  # i 24 giunti della policy
    "left_hip_pitch_joint": 0, "left_hip_roll_joint": 1, "left_hip_yaw_joint": 2,  # gamba sinistra: anca
    "left_knee_joint": 3, "left_ankle_pitch_joint": 4, "left_ankle_roll_joint": 5,  # gamba sinistra: ginocchio, caviglia
    "right_hip_pitch_joint": 6, "right_hip_roll_joint": 7, "right_hip_yaw_joint": 8,  # gamba destra: anca
    "right_knee_joint": 9, "right_ankle_pitch_joint": 10, "right_ankle_roll_joint": 11,  # gamba destra: ginocchio, caviglia
    "waist_roll_joint": 12, "waist_yaw_joint": 13,  # vita (l'indice 14 e' un giunto extra)
    "left_shoulder_pitch_joint": 15, "left_shoulder_roll_joint": 16,  # braccio sinistro: spalla
    "left_shoulder_yaw_joint": 17, "left_elbow_joint": 18, "left_wrist_roll_joint": 19,  # braccio sinistro: spalla, gomito, polso
    "right_shoulder_pitch_joint": 22, "right_shoulder_roll_joint": 23,  # braccio destro: spalla (20 e 21 sono extra)
    "right_shoulder_yaw_joint": 24, "right_elbow_joint": 25, "right_wrist_roll_joint": 26,  # braccio destro: spalla, gomito, polso
}
EXTRA_JOINTS = {14: (100.0, 2.0), 20: (20.0, 1.0), 21: (20.0, 1.0), 27: (20.0, 1.0), 28: (20.0, 1.0)}  # indice -> (kp, kd): tenuti a 0
CONTROL_DT = 0.005  # periodo del controllo: 5 ms = 200 Hz
STAND_TIME = 3.0  # secondi per passare dalla posa attuale alla posa di default

CONF_MIN, MIN_BOX_H, CENTER_ZONE = 0.5, 0.25, (0.2, 0.8)  # confidenza minima, altezza minima del riquadro (25% immagine), zona centrale (20-80% larghezza)
CONFIRM_FRAMES, ABSENT_FRAMES = 3, 15  # rilevamenti consecutivi per salutare; fotogrammi senza persona per ri-armare (1,5 s a 10 Hz)


class Greeter:  # l'intero controllore: stato, callback DDS, controllo, percezione
    def __init__(self, args):  # costruttore: prepara tutto prima di toccare il DDS
        self.args = args  # opzioni da riga di comando
        # apro l'ONNX solo per leggerne i metadati (dizionario di stringhe)
        meta = ort.InferenceSession(str(POLICY), providers=["CPUExecutionProvider"]).get_modelmeta().custom_metadata_map
        self.names = meta["joint_names"].split(",")  # elenco dei 24 nomi dei giunti, nell'ordine della policy
        f = lambda k: [float(x) for x in meta[k].split(",")]  # noqa: E731  (da stringa "1,2,3" a lista di numeri)
        self.default = dict(zip(self.names, f("default_joint_pos")))  # nome -> posizione di default del giunto
        self.gains = dict(zip(self.names, zip(f("joint_stiffness"), f("joint_damping"))))  # nome -> (kp, kd)
        self.yolo = YOLO(str(HERE / "weights" / "yolo11n.pt"))  # carico YOLO (pesi in locale)
        self.crc = CRC()  # calcolatore di checksum
        self.low_cmd = unitree_hg_msg_dds__LowCmd_()  # il messaggio di comando riutilizzato a ogni ciclo
        self.low_state = None  # ultimo stato ricevuto dal simulatore (None finche' non ne arriva uno)
        self.t_start = None  # istante (reale) in cui parte la fase di alzata
        self.start_q = None  # posizioni dei giunti all'avvio: punto di partenza dell'alzata
        self.imgs = queue.Queue(maxsize=1)  # coda di UNA sola immagine: la percezione vede sempre la piu' recente
        self.running = True  # False = il thread di percezione deve uscire
        self.wave_t0 = None  # orologio reale (perf_counter) dell'inizio del saluto
        self.last_img_wall = None  # orologio reale dell'ultima immagine ricevuta (serve a capire quando finiscono)
        # contatori e misure che finiranno in controller_log.json:
        self.log = {"frames_received": 0, "frames_dropped": 0, "frames_person": 0, "max_conf": 0.0,
                    "first_detection_stamp": None, "wave_starts_stamp": [], "events": [],
                    "transport_ms": [], "yolo_ms": [], "decode_ms": [], "camera_to_wave_ms": [], "lowcmd_sent": 0}

    # --- DDS
    def Init(self):  # crea editore e sottoscrittori DDS
        self.pub = ChannelPublisher("rt/lowcmd", LowCmd_)  # editore dei comandi ai motori
        self.pub.Init()  # lo attivo
        self.pub_ann = ChannelPublisher(TOPIC_ANNOTATED, CameraImage_)  # editore delle immagini annotate (per la finestrina)
        self.pub_ann.Init()  # lo attivo
        ChannelSubscriber("rt/lowstate", LowState_).Init(self.OnLowState, 10)  # stato dei motori -> OnLowState (coda 10)
        ChannelSubscriber(TOPIC_CAMERA, CameraImage_).Init(self.OnImage, 2)  # immagini -> OnImage (coda 2)

    def OnLowState(self, msg):  # chiamata da DDS a ogni nuovo stato dei motori
        self.low_state = msg  # tengo solo l'ultimo

    def OnImage(self, msg):  # chiamata da DDS a ogni nuova immagine
        self.log["transport_ms"].append((time.time() - msg.wall) * 1000)  # ritardo di trasporto: ora - ora di pubblicazione
        self.last_img_wall = time.time()  # ricordo quando e' arrivata l'ultima
        self.log["frames_received"] += 1  # conto le immagini ricevute
        try:  # se in coda c'e' ancora una immagine non elaborata...
            self.imgs.get_nowait()  # ...la tolgo: se la percezione e' in ritardo si scarta l'immagine vecchia
            self.log["frames_dropped"] += 1  # e conto lo scarto
        except queue.Empty:  # coda vuota: nulla da scartare
            pass  # va bene cosi'
        self.imgs.put(msg)  # metto la nuova immagine

    # --- controllo a 200 Hz
    def SetMotor(self, idx, q, kp, kd):  # riempie il comando di UN motore
        m = self.low_cmd.motor_cmd[idx]  # il motore numero idx dentro il messaggio
        # mode=1: motore attivo; q: posizione voluta; dq e tau a 0; kp, kd: rigidezza e smorzamento del PD
        m.mode, m.q, m.dq, m.tau, m.kp, m.kd = 1, float(q), 0.0, 0.0, float(kp), float(kd)

    def Control(self):  # eseguita ogni 5 ms da RecurrentThread
        if self.low_state is None:  # senza stato non so da dove partire
            return  # salto questo ciclo
        now = time.perf_counter()  # orologio reale
        if self.t_start is None:  # primissimo ciclo con lo stato disponibile
            self.t_start = now  # inizia l'alzata
            self.start_q = {n: self.low_state.motor_state[JOINT_TO_IDL[n]].q for n in self.names}  # posa di partenza letta dal simulatore
        t = now - self.t_start  # secondi dall'inizio
        if t < STAND_TIME:  # dalla posa attuale alla posa di default
            a = arm_wave.smoothstep(t / STAND_TIME)  # fattore 0 -> 1 con partenza e arrivo dolci
            target = {n: self.start_q[n] + (self.default[n] - self.start_q[n]) * a for n in self.names}  # interpolazione per ogni giunto
        else:  # alzata finita
            target = dict(self.default)  # il bersaglio e' la posa di default
            if self.wave_t0 is not None:  # se e' in corso un saluto...
                target.update(arm_wave.wave_pose(self.default, now - self.wave_t0))  # ...il braccio destro segue la traiettoria del saluto
        for n in self.names:  # per ognuno dei 24 giunti...
            self.SetMotor(JOINT_TO_IDL[n], target[n], *self.gains[n])  # ...scrivo posizione voluta e guadagni
        for idx, (kp, kd) in EXTRA_JOINTS.items():  # per i 5 giunti extra...
            self.SetMotor(idx, 0.0, kp, kd)  # ...posizione 0, tenuti fermi
        self.low_cmd.crc = self.crc.Crc(self.low_cmd)  # calcolo il checksum del messaggio completo
        self.pub.Write(self.low_cmd)  # pubblico il comando
        self.log["lowcmd_sent"] += 1  # conto i comandi inviati

    # --- percezione e decisione
    def Perception(self):  # gira nel thread principale: immagine -> YOLO -> macchina a stati
        state, consec, absent, armed = "IDLE", 0, 0, True  # stato; rilevamenti consecutivi; fotogrammi senza persona; "armato" = puo' salutare
        while self.running:  # finche' non si decide di uscire
            try:  # aspetto un'immagine al massimo 0,5 s
                msg = self.imgs.get(timeout=0.5)  # prendo l'immagine piu' recente
            except queue.Empty:  # nessuna immagine
                if self.last_img_wall is not None and time.time() - self.last_img_wall > self.args.idle_exit:  # ne sono arrivate e poi piu' nulla da > 4 s
                    self.running = False  # le immagini sono finite: il simulatore ha chiuso
                continue  # riprovo (o esco dal while)
            t0 = time.perf_counter()  # inizio decodifica
            bgr = cv2.imdecode(np.frombuffer(bytes(msg.jpeg), np.uint8), cv2.IMREAD_COLOR)  # da byte JPEG a immagine BGR
            t1 = time.perf_counter()  # fine decodifica / inizio YOLO
            res = self.yolo(bgr, verbose=False, conf=0.25, classes=[0])[0]  # YOLO: solo classe 0 ("person"), soglia bassa; poi filtro io
            t2 = time.perf_counter()  # fine YOLO
            self.log["decode_ms"].append((t1 - t0) * 1000)  # registro il tempo di decodifica
            self.log["yolo_ms"].append((t2 - t1) * 1000)  # registro il tempo di YOLO
            best = None  # migliore confidenza fra i riquadri validi
            dets = []  # tutti i riquadri trovati, con l'esito del filtro (servono a disegnarli)
            for box, conf in zip(res.boxes.xyxy.cpu().numpy(), res.boxes.conf.cpu().numpy()):  # per ogni riquadro trovato
                h_rel = (box[3] - box[1]) / msg.height  # altezza del riquadro in frazione dell'immagine
                cx = (box[0] + box[2]) / 2 / msg.width  # posizione orizzontale del centro (0 = bordo sinistro, 1 = destro)
                valid = conf >= CONF_MIN and h_rel >= MIN_BOX_H and CENTER_ZONE[0] <= cx <= CENTER_ZONE[1]  # abbastanza sicuro, grande e centrale
                dets.append((box, float(conf), bool(valid)))  # ricordo riquadro, confidenza ed esito
                if valid and (best is None or conf > best):  # tengo il piu' sicuro fra i validi
                    best = float(conf)  # aggiorno
            seen = best is not None  # in questo fotogramma c'e' una persona valida?
            if seen:  # se si'...
                self.log["frames_person"] += 1  # conto i fotogrammi con persona
                self.log["max_conf"] = max(self.log["max_conf"], best)  # aggiorno la confidenza massima
                if self.log["first_detection_stamp"] is None:  # prima volta in assoluto
                    self.log["first_detection_stamp"] = round(msg.stamp, 2)  # annoto il tempo di simulazione
                    cv2.imwrite(str(Path(self.args.out) / "1_primo_rilevamento.png"), res.plot())  # salvo l'immagine col riquadro
            consec = consec + 1 if seen else 0  # rilevamenti consecutivi: +1 se visto, altrimenti si azzera
            absent = 0 if seen else absent + 1  # fotogrammi senza persona di fila
            stand_done = self.t_start is not None and (time.perf_counter() - self.t_start) >= STAND_TIME  # alzata terminata? (prima di allora non si saluta)
            if state == "WAVING" and time.perf_counter() - self.wave_t0 > arm_wave.WAVE_TOTAL:  # il saluto e' finito (4,6 s reali)
                state, absent = "COOLDOWN", 0  # passo al riposo e riparto a contare le assenze
            if state == "COOLDOWN" and absent >= ABSENT_FRAMES:  # la persona e' sparita da abbastanza tempo
                state, armed = "IDLE", True  # ri-armo: una nuova persona potra' essere salutata
            if state == "IDLE" and armed and consec >= CONFIRM_FRAMES and stand_done:  # armato, 3 visti di fila, robot pronto
                state, armed = "WAVING", False  # comincio a salutare, e non ri-saluto la stessa presenza
                self.wave_t0 = time.perf_counter()  # il thread di controllo vede wave_t0 e muove il braccio
                self.log["wave_starts_stamp"].append(round(msg.stamp, 2))  # annoto il tempo di simulazione dell'immagine decisiva
                self.log["camera_to_wave_ms"].append((time.time() - msg.wall) * 1000)  # pubblicazione dell'immagine -> comando
                self.log["events"].append("t_sim=%.2f: saluto" % msg.stamp)  # evento leggibile
                cv2.imwrite(str(Path(self.args.out) / "2_inizio_saluto.png"), res.plot())  # salvo l'immagine decisiva
            self.Annotate(bgr, msg, dets, state, consec)  # pubblico l'immagine con riquadri e stato per la finestrina
        self.Finish()  # fuori dal ciclo: scrivo il log ed esco

    def Annotate(self, bgr, msg, dets, state, consec):  # disegna cosa vede e cosa decide il controllore, e lo pubblica
        img = bgr.copy()  # lavoro su una copia: l'originale non va toccato
        h, w = img.shape[:2]  # altezza e larghezza in pixel
        for x in CENTER_ZONE:  # le due righe che delimitano la zona centrale (20% e 80% della larghezza)
            cv2.line(img, (int(x * w), 0), (int(x * w), h), (200, 200, 200), 1)  # linea verticale grigia sottile
        for box, conf, valid in dets:  # per ogni riquadro trovato da YOLO
            color = (0, 200, 0) if valid else (0, 140, 255)  # verde (BGR) = valido, arancione = scartato dal filtro
            x1, y1, x2, y2 = (int(v) for v in box)  # angoli del riquadro in pixel interi
            cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)  # disegno il riquadro
            label = "persona %.2f" % conf if valid else "scartato %.2f" % conf  # testo: confidenza e, se serve, "scartato"
            cv2.putText(img, label, (x1, max(15, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)  # scritta sopra il riquadro
        names = {"IDLE": "in attesa", "WAVING": "SALUTA", "COOLDOWN": "saluto fatto"}  # nome leggibile di ogni stato
        text = "%s | rilevamenti di fila %d/%d" % (names[state], min(consec, CONFIRM_FRAMES), CONFIRM_FRAMES)  # riga di stato in alto (il contatore si ferma a 3)
        cv2.rectangle(img, (0, 0), (w, 26), (0, 0, 0), -1)  # fascia nera per leggere bene il testo
        cv2.putText(img, text, (6, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)  # testo bianco
        _, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])  # comprimo in JPEG
        # pubblico mantenendo stamp e wall dell'immagine originale: la finestrina puo' misurare il ritardo totale
        self.pub_ann.Write(CameraImage_(stamp=msg.stamp, wall=msg.wall, width=w, height=h, jpeg=list(buf.tobytes())))

    def Finish(self):  # chiusura: riassume le misure, scrive il log, termina il processo
        def stat(v):  # da lista di misure a {mediana, massimo}
            return None if not v else {"mediana": round(float(np.median(v)), 1), "max": round(float(np.max(v)), 1)}
        lg = self.log  # abbreviazione
        for k in ("transport_ms", "yolo_ms", "decode_ms"):  # per le tre serie di tempi...
            lg[k] = stat(lg[k])  # ...sostituisco la lista con mediana e massimo
        lg["camera_to_wave_ms"] = [round(x, 1) for x in lg["camera_to_wave_ms"]]  # arrotondo
        lg["max_conf"] = round(lg["max_conf"], 2)  # arrotondo
        Path(self.args.out).mkdir(parents=True, exist_ok=True)  # cartella di uscita
        (Path(self.args.out) / "controller_log.json").write_text(json.dumps(lg, ensure_ascii=False, indent=1))  # scrivo il log
        print("[ctrl] fine:", json.dumps(lg, ensure_ascii=False), flush=True)  # e lo stampo
        os._exit(0)  # esco subito (i thread DDS non si fermano da soli)

    def Start(self):  # avvio: aspetta il simulatore, poi controllo + percezione
        while self.low_state is None:  # finche' non arriva il primo rt/lowstate...
            time.sleep(0.05)  # ...aspetto 50 ms alla volta
        print("[ctrl] lowstate ricevuto: parto (posa di default in %.1f s, poi percezione attiva)" % STAND_TIME, flush=True)  # messaggio
        RecurrentThread(interval=CONTROL_DT, target=self.Control, name="control").Start()  # thread di controllo ogni 5 ms
        self.Perception()  # il thread principale fa la percezione (non ritorna finche' non finiscono le immagini)


def main():  # punto d'ingresso
    ap = argparse.ArgumentParser()  # lettore delle opzioni
    ap.add_argument("--out", default=str(HERE / "out" / "prova"))  # cartella di uscita (log e immagini)
    ap.add_argument("--idle-exit", type=float, default=4.0, help="s senza immagini prima di terminare")  # soglia di fine
    args = ap.parse_args()  # leggo la riga di comando
    Path(args.out).mkdir(parents=True, exist_ok=True)  # creo la cartella di uscita
    g = Greeter(args)  # carica ONNX (meta) e YOLO prima di toccare il DDS
    ChannelFactoryInitialize(1, "lo")  # stesso dominio e interfaccia di unitree_mujoco/config.py
    g.Init()  # editore e sottoscrittori DDS
    g.Start()  # parte tutto


if __name__ == "__main__":  # solo se lanciato direttamente
    main()  # avvio
