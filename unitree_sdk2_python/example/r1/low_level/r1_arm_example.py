import math
import time

from unitree_sdk2py.core.channel import ChannelPublisher, ChannelSubscriber, ChannelFactoryInitialize
from unitree_sdk2py.idl.default import unitree_hg_msg_dds__LowCmd_
from unitree_sdk2py.idl.unitree_hg.msg.dds_ import LowCmd_, LowState_
from unitree_sdk2py.utils.crc import CRC
from unitree_sdk2py.utils.thread import RecurrentThread

# Indice di ogni motore dentro il messaggio LowCmd (stesso layout di r1_low_level_example.py)
LEGS_AND_WAIST = list(range(0, 14))               # 12 gambe + vita roll/yaw
LEFT_ARM = [15, 16, 17, 18, 19]
RIGHT_ARM = [22, 23, 24, 25, 26]
RIGHT_SHOULDER_ROLL = 23
RIGHT_ELBOW = 25
SHOULDER_PITCH = 22
LEFT_ELBOW = 18

# (kp, kd) per gruppo di giunti: vedi la lezione sul PD
GAINS_HOLD = (60.0, 2.0)    # gambe e vita: reggono il corpo
GAINS_ARM = (30.0, 1.5)     # braccia


class ArmExample:
    def __init__(self):
        self.time_ = 0.0
        self.control_dt_ = 0.002   # 2 ms -> 500 comandi al secondo
        self.low_cmd = unitree_hg_msg_dds__LowCmd_()
        self.low_state = None
        self.crc = CRC()

    def Init(self):
        self.pub = ChannelPublisher("rt/lowcmd", LowCmd_)
        self.pub.Init()
        self.sub = ChannelSubscriber("rt/lowstate", LowState_)
        self.sub.Init(self.OnLowState, 10)

    def OnLowState(self, msg: LowState_):
        self.low_state = msg      # ultimo stato ricevuto dal robot (qui non lo usiamo ancora)

    def Start(self):
        while self.low_state is None:
            time.sleep(0.1)
        RecurrentThread(interval=self.control_dt_, target=self.Step, name="control").Start()
        while True:
            time.sleep(1)

    def SetMotor(self, idx, q, kp, kd):
        m = self.low_cmd.motor_cmd[idx]
        m.mode = 1
        m.q = q
        m.dq = 0.0
        m.tau = 0.0
        m.kp = kp
        m.kd = kd

    def Step(self):
        self.time_ += self.control_dt_
        t = self.time_

        # 1) tutto il resto del corpo: tieni la posa zero
        for idx in LEGS_AND_WAIST:
            self.SetMotor(idx, 0.0, *GAINS_HOLD)
        for idx in LEFT_ARM + RIGHT_ARM:
            self.SetMotor(idx, 0.0, *GAINS_ARM)

        # 2) braccio destro: prima si alza di lato in 3 s, poi muove il gomito avanti e indietro
        raise_ratio = min(t / 3.0, 1.0)                       # 0 -> 1 in 3 secondi
        shoulder_roll = -1.4 * raise_ratio                    # -1.4 rad ~ -80 gradi (braccio in fuori)
        wave = math.sin(2.0 * math.pi * 1.0 * max(t - 3.0, 0.0))   # onda da -1 a +1, 1 volta al secondo
        elbow = 0.5 + 0.5 * wave * raise_ratio                # oscilla tra 0 e 1 rad
        shoulder_pitch = 0.5 + 0.5 * wave * raise_ratio
        left_elbow = 0.5 + 0.5 * wave * raise_ratio 

        self.SetMotor(RIGHT_SHOULDER_ROLL, shoulder_roll, *GAINS_ARM)
        self.SetMotor(RIGHT_ELBOW, elbow, *GAINS_ARM)
        self.SetMotor(SHOULDER_PITCH, shoulder_pitch, *GAINS_ARM)
        self.SetMotor(LEFT_ELBOW, left_elbow, *GAINS_ARM)

        self.low_cmd.crc = self.crc.Crc(self.low_cmd)
        self.pub.Write(self.low_cmd)


if __name__ == "__main__":
    input("Premi Invio per avviare (il simulatore deve essere gia' in esecuzione)...")
    ChannelFactoryInitialize(1, "lo")   # stesso dominio e interfaccia di config.py
    ex = ArmExample()
    ex.Init()
    ex.Start()
