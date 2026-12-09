"""Controllore del test: la policy di camminata `lungo1` (24 giunti) + il saluto scritto a mano sul braccio destro.
Processo SEPARATO dal simulatore (solo DDS). Riusa PolicyController di Unitree/nostro (r1_velocity_policy_controller.py) senza copiarlo:
qui si sostituisce soltanto, ogni 20 ms, il bersaglio dei 5 giunti del braccio destro con quello di arm_wave.py."""
import argparse  # opzioni
import json  # scrittura dei parametri del test (controller_cfg.json)
import sys  # sys.path
import time  # attese
from pathlib import Path  # percorsi

HERE = Path(__file__).resolve().parent  # cartella di questo file
REPO = HERE.parents[1]  # radice di unitree-r1-experiments
sys.path.insert(0, str(HERE))  # per importare arm_wave
sys.path.insert(0, str(REPO / "unitree_sdk2_python/example/r1/low_level"))  # per importare il controllore della policy
import arm_wave  # noqa: E402  (traiettoria del saluto)
from r1_velocity_policy_controller import PolicyController  # noqa: E402  (policy + PD + rampa iniziale)
from unitree_sdk2py.core.channel import ChannelFactoryInitialize  # noqa: E402  (DDS)
from unitree_sdk2py.utils.thread import RecurrentThread  # noqa: E402  (ciclo a 5 ms)

POLICY = HERE / "data" / "r1_policy_lungo1.onnx"  # copia dell'ONNX nel progetto


class WaveController(PolicyController):  # la policy di sempre, con il braccio destro preso dal saluto
    def __init__(self, *a, wave_start=None, mask_arm_obs=False, **kw):  # wave_start: secondi dall'avvio della policy (None = nessun saluto)
        super().__init__(*a, **kw)  # costruisce tutto come PolicyController
        self.mask_arm_obs = mask_arm_obs  # diagnostica: nascondere alla policy posizione e velocita' del braccio destro
        self.wave_start = wave_start  # quando parte il saluto
        self.default = dict(zip(self.joint_names, self.default_q))  # nome giunto -> posa di default
        self.arm_idx = {n: i for i, n in enumerate(self.joint_names) if n in arm_wave.RAISED}  # i 5 giunti del braccio destro

    def BuildObs(self, q, dq, quat, gyro, cmd):  # costruisce le 83 osservazioni della policy
        obs = super().BuildObs(q, dq, quat, gyro, cmd)  # osservazioni vere, come nel controllore di base
        if self.mask_arm_obs:  # diagnostica: la policy NON deve "vedere" il braccio destro in movimento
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
        self.low_cmd.reserve[0] = 1 if wave else 0  # marcatore per il simulatore (campo libero del messaggio): saluto in corso
        return cmd, action  # il resto del controllore invia target_q ai motori


def main():  # tutto il programma
    ap = argparse.ArgumentParser()  # opzioni
    ap.add_argument("--vx", type=float, default=0.0, help="velocita' in avanti richiesta alla policy (m/s)")  # comando di camminata
    ap.add_argument("--wave-start", type=float, default=None, help="secondi dopo l'avvio della policy in cui parte il saluto (omesso = mai)")
    ap.add_argument("--mask-arm-obs", action="store_true", help="diagnostica: nasconde alla policy posizione e velocita' del braccio destro")
    ap.add_argument("--stand-time", type=float, default=3.0, help="secondi per portarsi dalla posa iniziale a quella di default")
    ap.add_argument("--out", default=str(HERE / "out" / "prova"))  # cartella di uscita
    args = ap.parse_args()  # leggo
    ChannelFactoryInitialize(1, "lo")  # DDS: stesso dominio e interfaccia del simulatore
    ctrl = WaveController(str(POLICY), (args.vx, 0.0, 0.0), args.stand_time, False, wave_start=args.wave_start, mask_arm_obs=args.mask_arm_obs)  # controllore
    Path(args.out).mkdir(parents=True, exist_ok=True)  # cartella di uscita
    (Path(args.out) / "controller_cfg.json").write_text(json.dumps(
        {"vx": args.vx, "wave_start": args.wave_start, "stand_time": args.stand_time, "wave_total": arm_wave.WAVE_TOTAL, "mask_arm_obs": args.mask_arm_obs}))  # parametri del test
    ctrl.Init()  # crea editore rt/lowcmd e sottoscrittore rt/lowstate
    while ctrl.low_state is None:  # aspetto il primo rt/lowstate del simulatore
        time.sleep(0.1)  # pausa breve
    RecurrentThread(interval=0.005, target=ctrl.Step, name="control").Start()  # ciclo di controllo a 5 ms (come il controllore di base)
    while True:  # il programma principale non ha altro da fare: lo ferma lo script di lancio
        time.sleep(1)  # dormo


if __name__ == "__main__":  # eseguito come programma
    main()  # parte
