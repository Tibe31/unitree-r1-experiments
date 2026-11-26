import argparse
import math
import time

import numpy as np
import onnxruntime as ort

from unitree_sdk2py.core.channel import ChannelPublisher, ChannelSubscriber, ChannelFactoryInitialize
from unitree_sdk2py.idl.default import unitree_hg_msg_dds__LowCmd_
from unitree_sdk2py.idl.unitree_hg.msg.dds_ import LowCmd_, LowState_
from unitree_sdk2py.utils.crc import CRC
from unitree_sdk2py.utils.thread import RecurrentThread

# Esegue una policy di camminata addestrata con unitree_rl_mjlab (task Unitree-R1-Flat, file policy.onnx).
# Ordine dei giunti, posa di default, guadagni PD e scala delle azioni sono letti dai metadati dell'ONNX:
# il deploy.yaml del repo di addestramento ha una scala azioni diversa (0.25 per tutti) e NON va usato.

# Nome del giunto -> indice nel messaggio LowCmd/LowState (stesso layout del bridge e degli altri esempi)
JOINT_TO_IDL = {
    "left_hip_pitch_joint": 0, "left_hip_roll_joint": 1, "left_hip_yaw_joint": 2,
    "left_knee_joint": 3, "left_ankle_pitch_joint": 4, "left_ankle_roll_joint": 5,
    "right_hip_pitch_joint": 6, "right_hip_roll_joint": 7, "right_hip_yaw_joint": 8,
    "right_knee_joint": 9, "right_ankle_pitch_joint": 10, "right_ankle_roll_joint": 11,
    "waist_roll_joint": 12, "waist_yaw_joint": 13,
    "left_shoulder_pitch_joint": 15, "left_shoulder_roll_joint": 16,
    "left_shoulder_yaw_joint": 17, "left_elbow_joint": 18, "left_wrist_roll_joint": 19,
    "right_shoulder_pitch_joint": 22, "right_shoulder_roll_joint": 23,
    "right_shoulder_yaw_joint": 24, "right_elbow_joint": 25, "right_wrist_roll_joint": 26,
}

# Giunti presenti nel modello ma che la policy non comanda (in addestramento non esistono): tenuti a 0
EXTRA_JOINTS = {
    14: (100.0, 2.0),   # waist_pitch
    20: (20.0, 1.0), 21: (20.0, 1.0),   # polso sinistro: pitch, yaw
    27: (20.0, 1.0), 28: (20.0, 1.0),   # polso destro: pitch, yaw
}
NUM_MOTOR_HG = 35

CONTROL_DT = 0.005          # 5 ms: il comando viene ripubblicato a ogni passo fisico del simulatore
POLICY_EVERY = 4            # la rete gira ogni 4 passi = 20 ms = 50 Hz (come in addestramento)
GAIT_PERIOD = 0.6           # s, periodo della fase del passo (come nel task)
CMD_LIMITS = ((-0.5, 1.0), (-0.5, 0.5), (-1.0, 1.0))   # vx, vy, wz: gli stessi limiti del deploy ufficiale
CMD_RAMP = 2.0              # s: il comando sale gradualmente da 0 al valore richiesto
FALL_GRAVITY_Z = -math.cos(1.0)   # busto inclinato di oltre 1 rad: si smette di comandare e si smorza
DAMPING_KD = 3.0


def meta_floats(meta, key):
    return np.array([float(x) for x in meta[key].split(",")], dtype=np.float32)


def smoothstep(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3.0 - 2.0 * x)


class PolicyController:
    def __init__(self, onnx_path, cmd, stand_time, dry_run, action_delay=0):
        self.session = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
        meta = self.session.get_modelmeta().custom_metadata_map
        self.joint_names = meta["joint_names"].split(",")
        self.default_q = meta_floats(meta, "default_joint_pos")
        self.kp = meta_floats(meta, "joint_stiffness")
        self.kd = meta_floats(meta, "joint_damping")
        self.scale = meta_floats(meta, "action_scale")
        self.n = len(self.joint_names)
        assert self.session.get_inputs()[0].shape == [1, 83], "la rete non ha 83 ingressi"
        self.idl = [JOINT_TO_IDL[name] for name in self.joint_names]

        self.cmd_target = np.array(cmd, dtype=np.float32)
        self.stand_time = stand_time
        self.dry_run = dry_run

        self.low_cmd = unitree_hg_msg_dds__LowCmd_()
        self.low_state = None
        self.crc = CRC()

        self.tick = 0
        self.start_q = None
        self.policy_tick0 = None
        self.phase = 0.0
        self.last_action = np.zeros(self.n, dtype=np.float32)
        self.target_q = self.default_q.copy()
        self.fallen = False
        self.action_delay = action_delay
        # Coda di azioni: parte con action_delay azioni nulle, quindi l'azione calcolata viene applicata dopo action_delay passi
        self.action_queue = [np.zeros(self.n, dtype=np.float32) for _ in range(action_delay)]

    def Init(self):
        self.pub = ChannelPublisher("rt/lowcmd", LowCmd_)
        self.pub.Init()
        self.sub = ChannelSubscriber("rt/lowstate", LowState_)
        self.sub.Init(self.OnLowState, 10)

    def OnLowState(self, msg: LowState_):
        self.low_state = msg

    def Start(self):
        while self.low_state is None:
            time.sleep(0.1)
        print(f"Giunti della policy: {self.n}. Posa iniziale -> posa di default in {self.stand_time:.1f} s, poi la policy.")
        RecurrentThread(interval=CONTROL_DT, target=self.Step, name="control").Start()
        while True:
            time.sleep(1)

    def SetMotor(self, idx, q, kp, kd):
        m = self.low_cmd.motor_cmd[idx]
        m.mode = 1
        m.q = float(q)
        m.dq = 0.0
        m.tau = 0.0
        m.kp = float(kp)
        m.kd = float(kd)

    def ReadState(self):
        s = self.low_state
        q = np.array([s.motor_state[i].q for i in self.idl], dtype=np.float32)
        dq = np.array([s.motor_state[i].dq for i in self.idl], dtype=np.float32)
        quat = np.array(s.imu_state.quaternion, dtype=np.float32)    # w, x, y, z
        gyro = np.array(s.imu_state.gyroscope, dtype=np.float32)     # velocita' angolare nel sistema del busto
        return q, dq, quat, gyro

    @staticmethod
    def ProjectedGravity(quat):
        # Gravita' (0, 0, -1) espressa nel sistema del busto: a robot dritto vale (0, 0, -1)
        w, x, y, z = quat
        return -np.array([2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)], dtype=np.float32)

    def BuildObs(self, q, dq, quat, gyro, cmd):
        # Stesso ordine del task: base_ang_vel, projected_gravity, command, phase, joint_pos, joint_vel, actions
        phase = np.array([math.sin(2 * math.pi * self.phase), math.cos(2 * math.pi * self.phase)], dtype=np.float32)
        if np.linalg.norm(cmd) < 0.1:
            phase[:] = 0.0
        obs = np.concatenate([gyro, self.ProjectedGravity(quat), cmd, phase, q - self.default_q, dq, self.last_action])
        return obs.astype(np.float32)[None, :]

    def PolicyStep(self, q, dq, quat, gyro, policy_time):
        cmd = np.clip(self.cmd_target, [l[0] for l in CMD_LIMITS], [l[1] for l in CMD_LIMITS])
        cmd = cmd * smoothstep(policy_time / CMD_RAMP)
        self.phase = (self.phase + POLICY_EVERY * CONTROL_DT / GAIT_PERIOD) % 1.0
        obs = self.BuildObs(q, dq, quat, gyro, cmd)
        action = self.session.run(None, {"obs": obs})[0][0]
        self.last_action = action.astype(np.float32)   # la rete "crede" di aver inviato questa azione
        # Ritardo artificiale: ai motori arriva l'azione calcolata action_delay passi fa (all'inizio: azione nulla)
        self.action_queue.append(self.last_action)
        applied = self.action_queue.pop(0)
        if self.dry_run:
            self.target_q = self.default_q.copy()     # la rete gira, ma il robot resta nella posa di default
        else:
            self.target_q = self.default_q + applied * self.scale
        return cmd, action

    def Step(self):
        self.tick += 1
        t = self.tick * CONTROL_DT
        q, dq, quat, gyro = self.ReadState()
        gravity = self.ProjectedGravity(quat)

        if self.start_q is None:
            self.start_q = q.copy()

        if not self.fallen and gravity[2] > FALL_GRAVITY_Z:
            self.fallen = True
            print(f"Busto troppo inclinato (gravita' z = {gravity[2]:.2f}): smorzo i motori e smetto di comandare.")

        if self.fallen:
            for i in range(NUM_MOTOR_HG):
                self.SetMotor(i, 0.0, 0.0, DAMPING_KD)
        else:
            if t < self.stand_time:
                # Dalla posa iniziale alla posa di default, con andamento morbido
                self.target_q = self.start_q + (self.default_q - self.start_q) * smoothstep(t / self.stand_time)
            else:
                if self.policy_tick0 is None:
                    self.policy_tick0 = self.tick
                    print("Posa di default raggiunta: parte la policy" + (" (--dry-run: la rete non comanda i motori)." if self.dry_run else "."))
                k = self.tick - self.policy_tick0
                if k % POLICY_EVERY == 0:
                    cmd, action = self.PolicyStep(q, dq, quat, gyro, k * CONTROL_DT)
                    if (k // POLICY_EVERY) % 50 == 0:     # una riga al secondo
                        print(f"t={k * CONTROL_DT:5.1f}s  cmd={np.round(cmd, 2)}  gravita'_z={gravity[2]:+.2f}  "
                              f"|azione|max={np.abs(action).max():.2f}  |q-default|max={np.abs(q - self.default_q).max():.2f}")
            for i in range(self.n):
                self.SetMotor(self.idl[i], self.target_q[i], self.kp[i], self.kd[i])
            for idx, (kp, kd) in EXTRA_JOINTS.items():
                self.SetMotor(idx, 0.0, kp, kd)

        self.low_cmd.crc = self.crc.Crc(self.low_cmd)
        self.pub.Write(self.low_cmd)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Esegue una policy di velocita' R1 (ONNX) sul simulatore unitree_mujoco.")
    parser.add_argument("policy", help="percorso di policy.onnx")
    parser.add_argument("--vx", type=float, default=0.0, help="velocita' in avanti, m/s (limiti -0.5..1.0)")
    parser.add_argument("--vy", type=float, default=0.0, help="velocita' laterale, m/s (limiti -0.5..0.5)")
    parser.add_argument("--wz", type=float, default=0.0, help="velocita' di rotazione, rad/s (limiti -1.0..1.0)")
    parser.add_argument("--stand-time", type=float, default=3.0, help="secondi per andare dalla posa iniziale a quella di default")
    parser.add_argument("--dry-run", action="store_true", help="esegue la rete e stampa i valori, ma comanda solo la posa di default")
    parser.add_argument("--action-delay", type=int, default=0, help="ritardo artificiale delle azioni, in passi della policy (1 passo = 20 ms)")
    args = parser.parse_args()
    if args.action_delay < 0:
        parser.error("--action-delay deve essere >= 0")

    input("Premi Invio per avviare (il simulatore deve essere gia' in esecuzione)...")
    ChannelFactoryInitialize(1, "lo")   # stesso dominio e interfaccia di config.py
    ctrl = PolicyController(args.policy, (args.vx, args.vy, args.wz), args.stand_time, args.dry_run, args.action_delay)
    if args.action_delay:
        print(f"Ritardo artificiale delle azioni: {args.action_delay} passi = {args.action_delay * POLICY_EVERY * CONTROL_DT * 1000:.0f} ms.")
    ctrl.Init()
    ctrl.Start()
