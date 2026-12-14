"""Controllore del test: la policy di camminata `lungo1` (24 giunti) + il saluto scritto a mano sul braccio destro.
Processo SEPARATO dal simulatore (solo DDS). Riusa PolicyController di Unitree/nostro (r1_velocity_policy_controller.py) senza copiarlo:
qui si sostituisce soltanto, ogni 20 ms, il bersaglio dei 5 giunti del braccio destro con quello di arm_wave.py.
Struttura pensata per il passaggio al robot vero:
  - parti "per il robot vero": rete (--domain, --iface), livello di sicurezza (safety.py: limiti dei giunti, watchdog, limite di velocita');
  - parti "SOLO PER TEST", tutte spente di default: ritardi (--cmd-delay-ms, --state-delay-ms), guadagni (--kp-scale, --kd-scale),
    marcatore del saluto (--test-marker), osservazioni del braccio nascoste (--mask-arm-obs)."""
import argparse  # opzioni
import json  # scrittura dei parametri e delle statistiche
import sys  # sys.path
import time  # attese e orologio
from pathlib import Path  # percorsi

import numpy as np  # array

HERE = Path(__file__).resolve().parent  # cartella di questo file
REPO = HERE.parents[1]  # radice di unitree-r1-experiments
sys.path.insert(0, str(HERE))  # per importare arm_wave, safety, perturb
sys.path.insert(0, str(REPO / "unitree_sdk2_python/example/r1/low_level"))  # per importare il controllore della policy
import arm_wave  # noqa: E402  (traiettoria del saluto)
import perturb  # noqa: E402  (SOLO TEST: ritardi)
import safety  # noqa: E402  (limiti, watchdog)
from r1_velocity_policy_controller import PolicyController  # noqa: E402  (policy + PD + rampa iniziale)
from unitree_sdk2py.core.channel import ChannelFactoryInitialize  # noqa: E402  (DDS)
from unitree_sdk2py.utils.thread import RecurrentThread  # noqa: E402  (ciclo a 5 ms)

POLICY = HERE / "data" / "r1_policy_lungo1.onnx"  # copia dell'ONNX nel progetto
LIMITS = HERE / "data" / "joint_limits.json"  # limiti dei giunti generati dal modello (export_joint_limits.py)
CONTROL_DT = 0.005  # s: periodo del ciclo di controllo (come nel controllore di base)


class WaveController(PolicyController):  # la policy di sempre, con il braccio destro preso dal saluto
    def __init__(self, *a, wave_start=None, mask_arm_obs=False, test_marker=False, kp_scale=1.0, kd_scale=1.0,
                 state_delay_s=0.0, safety_on=True, max_target_speed=None, stale_s=0.2, **kw):  # opzioni del test e della sicurezza
        super().__init__(*a, **kw)  # costruisce tutto come PolicyController
        self.mask_arm_obs = mask_arm_obs  # SOLO TEST (diagnostica): nascondere alla policy posizione e velocita' del braccio destro
        self.test_marker = test_marker  # SOLO TEST: scrivere il marcatore "saluto in corso" in reserve[0]
        self.wave_start = wave_start  # quando parte il saluto
        self.default = dict(zip(self.joint_names, self.default_q))  # nome giunto -> posa di default
        self.arm_idx = {n: i for i, n in enumerate(self.joint_names) if n in arm_wave.RAISED}  # i 5 giunti del braccio destro
        self.kp = self.kp * np.float32(kp_scale)  # SOLO TEST: guadagno di posizione moltiplicato (1.0 = come nel training)
        self.kd = self.kd * np.float32(kd_scale)  # SOLO TEST: guadagno di smorzamento moltiplicato
        self.state_line = perturb.DelayLine(state_delay_s) if state_delay_s > 0 else None  # SOLO TEST: coda dello stato letto in ritardo
        # --- sicurezza (vale anche sul robot vero) ---
        self.guard = None  # filtro dei bersagli (creato sotto se la sicurezza e' accesa)
        self.watchdog = safety.Watchdog(stale_s) if safety_on else None  # cane da guardia sullo stato in arrivo
        self.idl_pos = {idl: i for i, idl in enumerate(self.idl)}  # indice nel messaggio -> posizione nell'ordine della policy
        if safety_on:  # limiti letti dal modello, non scritti a mano
            lo, hi, self.torque_limit = safety.load_limits(LIMITS, self.joint_names)  # limiti di posizione e coppia dei 24 giunti
            self.guard = safety.TargetGuard(lo, hi, CONTROL_DT, max_speed=max_target_speed)  # filtro dei bersagli
        self.watchdog_tripped = False  # True se il cane da guardia ha fermato il controllo

    def OnLowState(self, msg):  # chiamato a ogni rt/lowstate ricevuto
        super().OnLowState(msg)  # memorizza il messaggio
        if self.watchdog is not None:  # se la sicurezza e' accesa...
            self.watchdog.feed()  # ...segno che lo stato e' fresco

    def ReadState(self):  # lettura dello stato del robot
        out = super().ReadState()  # lettura vera (q, dq, quaternione, giroscopio)
        if self.state_line is None:  # nessun ritardo di stato richiesto
            return out  # restituisco lo stato attuale
        self.state_line.push(out)  # SOLO TEST: metto lo stato attuale in coda...
        old = self.state_line.ready()  # ...e leggo quello vecchio di state_delay_s
        return old if old is not None else out  # all'inizio, finche' la coda non e' piena, uso lo stato attuale

    def Step(self):  # ogni 5 ms
        if self.watchdog is not None and not self.fallen and self.watchdog.expired():  # lo stato non arriva piu'?
            self.fallen = True  # uso lo stesso meccanismo di emergenza del controllore di base: smorza tutti i motori (kp=0, kd=3)
            self.watchdog_tripped = True  # lo annoto
            print("WATCHDOG: nessuno stato da %.0f ms: smorzo i motori." % (1000 * self.watchdog.age()), flush=True)  # lo dico
        super().Step()  # il ciclo di sempre

    def SetMotor(self, idx, q, kp, kd):  # ultimo passaggio prima del messaggio: qui si applica il filtro di sicurezza
        if self.guard is not None and kp > 0 and idx in self.idl_pos:  # solo giunti della policy con rigidezza (non la modalita' di smorzamento)
            q = self.guard.filter(self.idl_pos[idx], q)  # bersaglio tagliato ai limiti (ed eventualmente limitato in velocita')
        super().SetMotor(idx, q, kp, kd)  # poi si scrive il comando come prima

    def BuildObs(self, q, dq, quat, gyro, cmd):  # costruisce le 83 osservazioni della policy
        obs = super().BuildObs(q, dq, quat, gyro, cmd)  # osservazioni vere, come nel controllore di base
        if self.mask_arm_obs:  # SOLO TEST: la policy NON deve "vedere" il braccio destro in movimento
            for i in self.arm_idx.values():  # per ognuno dei 5 giunti del braccio destro...
                obs[0, 11 + i] = 0.0  # ...posizione (rispetto al default) = 0, come a braccio a riposo (indici 11..34: joint_pos)
                obs[0, 35 + i] = 0.0  # ...velocita' = 0 (indici 35..58: joint_vel)
        return obs  # osservazioni, eventualmente mascherate

    def PolicyStep(self, q, dq, quat, gyro, policy_time):  # chiamato ogni 20 ms dal controllore di base
        cmd, action = super().PolicyStep(q, dq, quat, gyro, policy_time)  # la policy decide TUTTI i 24 giunti (come prima)
        wave = {}  # bersagli del saluto (vuoto = nessun saluto ora)
        if self.wave_start is not None:  # se in questo test e' previsto un saluto...
            wave = arm_wave.wave_pose(self.default, policy_time - self.wave_start)  # ...bersagli dei 5 giunti a questo istante
        for name, target in wave.items():  # per ognuno dei 5 giunti del braccio destro...
            self.target_q[self.arm_idx[name]] = target  # ...SOSTITUISCO il bersaglio deciso dalla policy con quello del saluto
        if self.test_marker:  # SOLO TEST: il marcatore NON va usato sul robot vero
            self.low_cmd.reserve[0] = 1 if wave else 0  # campo libero del messaggio: saluto in corso (lo legge solo il nostro simulatore)
        return cmd, action  # il resto del controllore invia target_q ai motori

    def stats(self):  # numeri da salvare a fine prova
        s = {"watchdog_tripped": self.watchdog_tripped}  # il cane da guardia e' intervenuto?
        if self.watchdog is not None:  # eta' massima dello stato visto
            s["state_age_max_ms"] = round(1000 * self.watchdog.max_age, 1)
        if self.guard is not None:  # interventi del filtro di sicurezza
            s["n_clip"] = self.guard.n_clip  # bersagli tagliati ai limiti
            s["max_overshoot_rad"] = round(float(self.guard.max_overshoot), 4)  # il massimo superamento dei limiti
            s["clip_joints"] = {n: int(c) for n, c in zip(self.joint_names, self.guard.clip_by_joint) if c}  # quali giunti sono stati tagliati e quante volte
            s["n_rate"] = self.guard.n_rate  # variazioni limitate in velocita'
        if self.state_line is not None:  # ritardo dello stato realmente ottenuto
            s["state_delay"] = self.state_line.stats()
        if isinstance(self.pub, perturb.DelayedPublisher):  # ritardo del comando realmente ottenuto
            s["cmd_delay"] = self.pub.line.stats()
        return s  # dizionario


def main():  # tutto il programma
    ap = argparse.ArgumentParser()  # opzioni
    ap.add_argument("--vx", type=float, default=0.0, help="velocita' in avanti richiesta alla policy (m/s)")  # comando di camminata
    ap.add_argument("--wave-start", type=float, default=None, help="secondi dopo l'avvio della policy in cui parte il saluto (omesso = mai)")
    ap.add_argument("--stand-time", type=float, default=3.0, help="secondi per portarsi dalla posa iniziale a quella di default")
    ap.add_argument("--out", default=str(HERE / "out" / "prova"))  # cartella di uscita
    g = ap.add_argument_group("rete (anche per il robot vero)")  # gruppo: rete
    g.add_argument("--domain", type=int, default=1, help="dominio DDS (1 = simulatore unitree_mujoco; sul robot vero va verificato)")
    g.add_argument("--iface", default="lo", help="interfaccia di rete ('lo' = locale, per il simulatore; sul robot vero e' quella cablata)")
    g = ap.add_argument_group("sicurezza (anche per il robot vero)")  # gruppo: sicurezza
    g.add_argument("--no-safety", action="store_true", help="spegne limiti dei giunti e watchdog (solo per confronti)")
    g.add_argument("--max-target-speed", type=float, default=None, help="limite alla velocita' di variazione dei bersagli (rad/s); omesso = nessun limite")
    g.add_argument("--stale-ms", type=float, default=200.0, help="watchdog: se lo stato e' piu' vecchio di cosi' (ms) si smorzano i motori")
    g = ap.add_argument_group("SOLO TEST (spenti di default)")  # gruppo: solo test
    g.add_argument("--cmd-delay-ms", type=float, default=0.0, help="ritardo del comando ai motori (ms)")
    g.add_argument("--state-delay-ms", type=float, default=0.0, help="ritardo dello stato letto (ms)")
    g.add_argument("--kp-scale", type=float, default=1.0, help="moltiplica kp di tutti i giunti della policy")
    g.add_argument("--kd-scale", type=float, default=1.0, help="moltiplica kd di tutti i giunti della policy")
    g.add_argument("--mask-arm-obs", action="store_true", help="nasconde alla policy posizione e velocita' del braccio destro")
    g.add_argument("--test-marker", action="store_true", help="scrive il marcatore del saluto in reserve[0] (lo legge solo il nostro simulatore)")
    args = ap.parse_args()  # leggo
    ChannelFactoryInitialize(args.domain, args.iface)  # DDS: stesso dominio e interfaccia del simulatore
    ctrl = WaveController(str(POLICY), (args.vx, 0.0, 0.0), args.stand_time, False, wave_start=args.wave_start, mask_arm_obs=args.mask_arm_obs,
                          test_marker=args.test_marker, kp_scale=args.kp_scale, kd_scale=args.kd_scale, state_delay_s=args.state_delay_ms / 1000.0,
                          safety_on=not args.no_safety, max_target_speed=args.max_target_speed, stale_s=args.stale_ms / 1000.0)  # controllore
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)  # cartella di uscita
    (out / "controller_cfg.json").write_text(json.dumps(dict(vars(args), wave_total=arm_wave.WAVE_TOTAL)))  # parametri del test: tutte le opzioni usate
    ctrl.Init()  # crea editore rt/lowcmd e sottoscrittore rt/lowstate
    if args.cmd_delay_ms > 0:  # SOLO TEST: ritardo del comando
        ctrl.pub = perturb.DelayedPublisher(ctrl.pub, args.cmd_delay_ms / 1000.0)  # ogni messaggio parte con questo ritardo (vale per TUTTO il comando, saluto compreso)
    while ctrl.low_state is None:  # aspetto il primo rt/lowstate del simulatore
        time.sleep(0.1)  # pausa breve
    RecurrentThread(interval=CONTROL_DT, target=ctrl.Step, name="control").Start()  # ciclo di controllo a 5 ms (come il controllore di base)
    while True:  # il programma principale aggiorna le statistiche (lo ferma lo script di lancio)
        time.sleep(1)  # una volta al secondo
        (out / "controller_stats.json").write_text(json.dumps(ctrl.stats()))  # statistiche correnti


if __name__ == "__main__":  # eseguito come programma
    main()  # parte
