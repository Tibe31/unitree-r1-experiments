"""Simulatore del test "equilibrio mentre saluta": R1 con i piedi a terra (nessuna band, nessun sostegno).
Processo SEPARATO dal controllore: dialogano solo via DDS (rt/lowcmd e rt/lowstate, creati dal bridge di Unitree).
Registra a 50 Hz la verita' a terra (quota e inclinazione del bacino, spostamento, braccio destro, contatti dei piedi con il pavimento)
e scrive sim_log.json. Senza --viewer gira senza finestra; con --viewer apre la finestra di MuJoCo."""
import argparse  # opzioni da riga di comando
import json  # scrittura del log
import sys  # sys.path
import threading  # un thread per la fisica, uno per la finestra, il principale aspetta
import time  # orologio reale (per andare a velocita' reale)
from pathlib import Path  # percorsi

import mujoco  # motore di fisica
import numpy as np  # calcoli numerici
import onnxruntime as ort  # solo per leggere i metadati (posa di default) dell'ONNX

HERE = Path(__file__).resolve().parent  # cartella di questo file
REPO = HERE.parents[1]  # radice di unitree-r1-experiments
sys.path.insert(0, str(REPO / "unitree_mujoco/simulate_python"))  # config.py e bridge originali di Unitree (copia nel repo)
import config  # noqa: E402  (dominio DDS 1, interfaccia "lo", passo di simulazione 0,005 s)
from unitree_sdk2py.core.channel import ChannelFactoryInitialize  # noqa: E402  (avvia DDS)
from unitree_sdk2py_bridge import UnitreeSdk2Bridge  # noqa: E402  (collega MuJoCo ai topic DDS)

R1_SCENE = Path.home() / "workspace/unitree_mujoco/unitree_robots/r1/scene.xml"  # scena di Unitree (robot + pavimento)
LOG_EVERY = 10  # un campione ogni 10 passi fisici = 50 Hz
FALL_Z = 0.45  # m: bacino sotto questa quota = caduto
HOME_Z = 0.76  # m: quota iniziale del bacino (HOME_KEYFRAME del training)
FALL_TILT = 1.0  # rad: bacino inclinato oltre questo angolo = caduto
G = 9.81  # m/s^2: accelerazione di gravita' (per calcolare il peso del robot)


class Bridge(UnitreeSdk2Bridge):  # il bridge di Unitree, piu' la lettura del segnale "saluto in corso"
    first_cmd_sim = None  # tempo di simulazione del primo LowCmd (None finche' non arriva)
    wave_flag = 0  # ultimo valore di reserve[0] ricevuto: il controllore lo mette a 1 mentre il braccio esegue il saluto

    def LowCmdHandler(self, msg):  # chiamato a ogni LowCmd letto da DDS
        if self.first_cmd_sim is None:  # primo comando...
            self.first_cmd_sim = float(self.mj_data.time)  # ...ne ricordo l'istante
        self.wave_flag = int(msg.reserve[0])  # campo "reserve" del messaggio: lo usiamo solo come marcatore del test
        super().LowCmdHandler(msg)  # poi il comportamento originale (calcolo delle coppie)


def main():  # tutto il programma
    ap = argparse.ArgumentParser()  # lettore delle opzioni
    ap.add_argument("--duration", type=float, default=16.0, help="secondi simulati dopo il primo LowCmd")  # durata
    ap.add_argument("--max-wait", type=float, default=60.0, help="s reali di attesa del controllore")  # timeout
    ap.add_argument("--viewer", action="store_true", help="apre la finestra di MuJoCo (tasto C: punti di contatto, F: forze)")  # finestra
    ap.add_argument("--push", type=float, nargs=3, metavar=("T", "VX", "VY"), default=None,
                    help="spinta: a T s dal primo comando somma (VX, VY) m/s alla velocita' del bacino, come l'evento push_robot del training")  # spinta
    ap.add_argument("--payload", type=float, default=0.0, help="SOLO TEST: kg aggiunti al polso destro (oggetto in mano); COM invariato, inerzia scalata")
    ap.add_argument("--mass-scale", type=float, default=1.0, help="SOLO TEST: moltiplica massa e inerzia di tutto il robot")
    ap.add_argument("--domain", type=int, default=config.DOMAIN_ID, help="dominio DDS (default: quello di config.py)")
    ap.add_argument("--iface", default=config.INTERFACE, help="interfaccia di rete DDS (default: quella di config.py)")
    ap.add_argument("--out", default=str(HERE / "out" / "prova"))  # cartella di uscita
    args = ap.parse_args()  # leggo
    Path(args.out).mkdir(parents=True, exist_ok=True)  # creo la cartella

    model = mujoco.MjModel.from_xml_path(str(R1_SCENE))  # modello: robot sul pavimento
    model.opt.timestep = config.SIMULATE_DT  # passo 0,005 s come unitree_mujoco
    data = mujoco.MjData(model)  # stato
    if args.mass_scale != 1.0:  # SOLO TEST: robot piu' pesante o piu' leggero del modello
        model.body_mass[:] *= args.mass_scale  # massa di ogni corpo
        model.body_inertia[:] *= args.mass_scale  # e inerzia nella stessa proporzione (stessa densita', stessa forma)
    if args.payload > 0.0:  # SOLO TEST: oggetto in mano
        wrist = model.body("right_wrist_roll_link").id  # corpo del polso destro
        ratio = (model.body_mass[wrist] + args.payload) / model.body_mass[wrist]  # di quanto cresce la massa del corpo
        model.body_mass[wrist] += args.payload  # aggiungo la massa
        model.body_inertia[wrist] *= ratio  # inerzia scalata di pari misura (approssimazione: un oggetto vero sta fuori dal centro del polso)
    mujoco.mj_setConst(model, data)  # ricalcolo le grandezze derivate dalle masse (massa totale di ogni ramo, ecc.)
    # Condizione iniziale: il robot parte GIA' IN PIEDI nella posa di default della policy (stessa del training: bacino a 0,76 m).
    # Partendo con i giunti a zero e senza sostegno cade durante la rampa iniziale (verificato: caduto a 1,2 s).
    meta = ort.InferenceSession(str(HERE / "data" / "r1_policy_lungo1.onnx"), providers=["CPUExecutionProvider"]).get_modelmeta().custom_metadata_map
    names = meta["joint_names"].split(",")  # nomi dei 24 giunti
    default_q = [float(v) for v in meta["default_joint_pos"].split(",")]  # posa di default
    for n, v in zip(names, default_q):  # per ogni giunto...
        data.qpos[model.joint(n).qposadr[0]] = v  # ...imposto l'angolo di default
    data.qpos[2] = HOME_Z  # quota del bacino
    mujoco.mj_forward(model, data)  # calcolo la cinematica iniziale
    pelvis = model.body("pelvis").id  # indice del corpo "bacino"
    rsp_adr = model.joint("right_shoulder_pitch_joint").qposadr[0]  # posizione in qpos della spalla destra (pitch)
    rel_adr = model.joint("right_elbow_joint").qposadr[0]  # idem per il gomito destro
    floor_id = model.geom("floor").id  # indice della geometria "pavimento"
    foot_body = {"L": model.body("left_ankle_roll_link").id, "R": model.body("right_ankle_roll_link").id}  # corpi dei due piedi
    weight_n = float(model.body_subtreemass[pelvis]) * G  # peso del robot in newton (massa di tutto cio' che sta sotto il bacino)
    act_names = [model.actuator(i).name for i in range(model.nu)]  # nomi degli attuatori
    act_joint = model.actuator_trnid[:, 0]  # giunto mosso da ciascun attuatore
    act_dof = model.jnt_dofadr[act_joint]  # posizione del giunto nel vettore delle forze generalizzate
    act_lim = np.where(model.jnt_actfrclimited[act_joint] > 0, model.jnt_actfrcrange[act_joint, 1], np.inf)  # coppia massima del giunto (inf = nessun limite)
    tau = {"dem": np.zeros(model.nu), "app": np.zeros(model.nu), "sat": np.zeros(model.nu), "n": 0}  # massimi di coppia richiesta e applicata, passi al limite, passi totali

    def floor_contacts():  # contatti con il pavimento: quanti per piede, forza normale per piede, quanti da altre parti del corpo
        count = {"L": 0, "R": 0, "other": 0}  # numero di contatti: piede sinistro, destro, altre parti
        force = {"L": 0.0, "R": 0.0}  # forza normale totale (N) su ciascun piede
        wrench = np.zeros(6)  # buffer: forza (3) e momento (3) di un contatto, nel sistema del contatto
        for i in range(data.ncon):  # per ognuno dei contatti attivi in questo istante
            c = data.contact[i]  # il contatto i-esimo
            if floor_id not in (c.geom1, c.geom2):  # non coinvolge il pavimento: lo salto
                continue  # prossimo contatto
            other = c.geom2 if c.geom1 == floor_id else c.geom1  # l'altra geometria del contatto
            body = model.geom_bodyid[other]  # il corpo a cui appartiene
            key = "L" if body == foot_body["L"] else ("R" if body == foot_body["R"] else None)  # e' un piede?
            if key is None:  # non e' un piede (ginocchio, mano, busto...): segnale di caduta o di appoggio improprio
                count["other"] += 1  # lo conto a parte
                continue  # prossimo contatto
            count[key] += 1  # conto il contatto per quel piede
            mujoco.mj_contactForce(model, data, i, wrench)  # forza di questo contatto
            force[key] += float(wrench[0])  # la componente 0 e' la forza NORMALE (perpendicolare al pavimento)
        return count, force  # risultati

    ChannelFactoryInitialize(args.domain, args.iface)  # DDS: di default dominio 1, interfaccia "lo"
    bridge = Bridge(model, data)  # da ora legge rt/lowcmd e pubblica rt/lowstate
    log = {"dt_log": config.SIMULATE_DT * LOG_EVERY, "first_cmd_sim": None, "fell_at": None, "weight_n": round(weight_n, 1), "push": None,
           "payload_kg": args.payload, "mass_scale": args.mass_scale, "tau": None,
           "t": [], "z": [], "tilt": [], "x": [], "y": [], "wave": [], "rsp": [], "rel": [],
           "cl": [], "cr": [], "fl": [], "fr": [], "c_other": [], "sim_wall_s": None}  # il log che scriveremo
    done = threading.Event()  # segnale di fine
    locker = threading.Lock()  # un solo thread alla volta tocca `data` (fisica e finestra lo condividono)
    viewer = None  # per ora nessuna finestra
    if args.viewer:  # se richiesta...
        import mujoco.viewer as mjv  # ...importo il visualizzatore
        viewer = mjv.launch_passive(model, data)  # finestra "passiva": la aggiorniamo noi con viewer.sync()

    def sim_loop():  # thread della fisica
        t_wall0 = time.perf_counter()  # orologio reale di partenza
        step = 0  # contatore dei passi
        stop_at = None  # tempo di simulazione in cui fermarsi
        while True:  # ciclo dei passi
            t0 = time.perf_counter()  # inizio del passo
            fc = bridge.first_cmd_sim  # tempo del primo comando (o None)
            if viewer is not None and not viewer.is_running():  # finestra chiusa dall'utente
                print("[sim] finestra chiusa: esco", flush=True)  # lo dico
                break  # esco
            if fc is None:  # il controllore non e' ancora partito:
                if time.perf_counter() - t_wall0 > args.max_wait:  # timeout
                    print("[sim] nessun LowCmd: esco", flush=True)  # lo dico
                    break  # esco
                time.sleep(0.01)  # il robot resta FERMO (senza comandi crollerebbe): la fisica non avanza
                continue  # riprovo
            with locker:  # sezione protetta: la finestra non legge `data` a meta' passo
                mujoco.mj_step(model, data)  # UN passo di fisica con i comandi arrivati dal controllore
                step += 1  # conto il passo
                tau["n"] += 1  # idem, per le statistiche di coppia
                app = np.abs(data.qfrc_actuator[act_dof])  # coppia effettivamente applicata a ciascun giunto (dopo i limiti del modello)
                tau["dem"] = np.maximum(tau["dem"], np.abs(data.ctrl))  # coppia richiesta dal PD (il bridge la scrive in ctrl): massimo visto
                tau["app"] = np.maximum(tau["app"], app)  # massimo della coppia applicata
                tau["sat"] += app >= 0.999 * act_lim  # un passo in piu' "al limite" per i giunti che lo toccano (bool sommati come 0/1)
                if args.push is not None and log["push"] is None and data.time - fc >= args.push[0]:  # e' il momento della spinta (una sola volta)
                    data.qvel[0] += args.push[1]  # sommo VX alla velocita' del bacino lungo x (sistema del mondo; il robot guarda verso +x)
                    data.qvel[1] += args.push[2]  # sommo VY lungo y (sinistra del robot)
                    log["push"] = {"t": round(float(data.time - fc), 3), "vx": args.push[1], "vy": args.push[2]}  # lo registro
                if step % LOG_EVERY == 0:  # ogni 10 passi registro un campione
                    zax = data.xmat[pelvis].reshape(3, 3)[2, 2]  # componente z dell'asse z del bacino = coseno dell'inclinazione
                    tilt = float(np.arccos(np.clip(zax, -1.0, 1.0)))  # inclinazione del bacino rispetto alla verticale (rad)
                    count, force = floor_contacts()  # contatti con il pavimento in questo istante
                    log["t"].append(round(float(data.time - fc), 3))  # tempo dal primo comando
                    log["z"].append(round(float(data.qpos[2]), 4))  # quota del bacino
                    log["tilt"].append(round(tilt, 4))  # inclinazione
                    log["x"].append(round(float(data.qpos[0]), 4))  # posizione del bacino in x (avanti)
                    log["y"].append(round(float(data.qpos[1]), 4))  # posizione del bacino in y (lato)
                    log["wave"].append(bridge.wave_flag)  # il saluto e' in corso?
                    log["rsp"].append(round(float(data.qpos[rsp_adr]), 4))  # angolo reale spalla destra (pitch)
                    log["rel"].append(round(float(data.qpos[rel_adr]), 4))  # angolo reale gomito destro
                    log["cl"].append(count["L"])  # contatti del piede sinistro con il pavimento
                    log["cr"].append(count["R"])  # contatti del piede destro
                    log["fl"].append(round(force["L"], 1))  # forza normale sul piede sinistro (N)
                    log["fr"].append(round(force["R"], 1))  # forza normale sul piede destro (N)
                    log["c_other"].append(count["other"])  # contatti con il pavimento di parti che NON sono piedi
                    if log["fell_at"] is None and (data.qpos[2] < FALL_Z or tilt > FALL_TILT):  # caduto?
                        log["fell_at"] = round(float(data.time - fc), 2)  # istante della caduta
                        stop_at = data.time + 1.5  # continuo ancora 1,5 s per vederla, poi mi fermo
                finished = data.time - fc >= args.duration or (stop_at is not None and data.time >= stop_at)  # fine della prova?
            if finished:  # se si', esco (fuori dal lucchetto)
                break  # esco
            sleep = model.opt.timestep - (time.perf_counter() - t0)  # tempo avanzato rispetto ai 5 ms
            if sleep > 0:  # se ero piu' veloce del tempo reale...
                time.sleep(sleep)  # ...aspetto: velocita' reale
        log["tau"] = {"names": act_names, "limit": [None if np.isinf(v) else float(v) for v in act_lim], "demand_max": np.round(tau["dem"], 1).tolist(),
                      "applied_max": np.round(tau["app"], 1).tolist(), "sat_frac": np.round(tau["sat"] / max(tau["n"], 1), 4).tolist()}  # coppie: richiesta, applicata, frazione di tempo al limite
        log["first_cmd_sim"] = bridge.first_cmd_sim  # annoto il tempo del primo comando
        log["sim_wall_s"] = round(time.perf_counter() - t_wall0, 1)  # secondi reali impiegati
        done.set()  # avviso il programma principale

    def viewer_loop():  # thread della finestra: copia lo stato corrente nella finestra 50 volte al secondo
        while not done.is_set() and viewer.is_running():  # finche' si simula e la finestra e' aperta
            with locker:  # protetto: la fisica non cambia `data` durante la copia
                viewer.sync()  # aggiorno la finestra
            time.sleep(0.02)  # 50 fotogrammi al secondo

    threading.Thread(target=sim_loop, daemon=True).start()  # avvio la fisica
    viewer_thread = None  # thread della finestra (se c'e')
    if viewer is not None:  # se c'e' la finestra...
        viewer_thread = threading.Thread(target=viewer_loop, daemon=True)  # ...creo anche il suo thread
        viewer_thread.start()  # ...e lo avvio
    done.wait()  # aspetto la fine
    if viewer is not None:  # chiusura ORDINATA della finestra (altrimenti il processo termina con un errore di memoria)
        viewer_thread.join()  # aspetto che il thread della finestra smetta di usarla (esce da solo: `done` e' impostato)
        viewer.close()  # chiudo la finestra
    (Path(args.out) / "sim_log.json").write_text(json.dumps(log))  # scrivo il log
    print("[sim] finito: caduto=%s, %d campioni, %.1f s reali" % (log["fell_at"], len(log["t"]), log["sim_wall_s"] or 0), flush=True)  # riga finale


if __name__ == "__main__":  # eseguito come programma
    main()  # parte
