import math
import time

from unitree_sdk2py.core.channel import ChannelPublisher, ChannelSubscriber, ChannelFactoryInitialize
from unitree_sdk2py.idl.default import unitree_hg_msg_dds__LowCmd_
from unitree_sdk2py.idl.unitree_hg.msg.dds_ import LowCmd_, LowState_
from unitree_sdk2py.utils.crc import CRC
from unitree_sdk2py.utils.thread import RecurrentThread

# Indice di ogni motore dentro il messaggio LowCmd (stesso layout di r1_low_level_example.py)
ALL_JOINTS = list(range(0, 14)) + [15, 16, 17, 18, 19] + [22, 23, 24, 25, 26]
RIGHT_HIP_PITCH = 6
RIGHT_KNEE = 9

LEFT_HIP_PITCH = 0
LEFT_KNEE = 3

RIGHT_ELBOW = 25
LEFT_WRIST_ROLL_JOIN = 19

GAINS_HOLD = (60.0, 2.0)    # tutti i giunti che devono stare fermi
GAINS_LEG = (80.0, 2.0)     # anca e ginocchio che sollevano la gamba (piu' rigidi: reggono il peso)

PERIOD = 2.0                # secondi per un ciclo completo su-giu'
HIP_MAX = -0.9              # rad: coscia in avanti (negativo = avanti)
KNEE_MAX = 1.5              # rad: ginocchio piegato (positivo = piede indietro e in su)


class LegExample:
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
        self.low_state = msg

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

        # 1) tutti i giunti fermi nella posa zero
        for idx in ALL_JOINTS:
            self.SetMotor(idx, 0.0, *GAINS_HOLD)

        # 2) fase s: 0 -> 1 -> 0 con andamento morbido (parte e arriva ferma)
        s_dx = 0.5 * (1.0 - math.cos(2.0 * math.pi * t / PERIOD))
        s_sx = 0.5 * (1.0 - math.cos(2.0 * math.pi * (t - PERIOD / 2) / PERIOD))
        wave_elbow = math.sin(2.0 * math.pi * 1.0 * t)

        # 3) coscia in avanti e ginocchio piegato, insieme, nella stessa fase
        self.SetMotor(RIGHT_HIP_PITCH, HIP_MAX * s_dx, *GAINS_LEG)
        self.SetMotor(RIGHT_KNEE, KNEE_MAX * s_dx, *GAINS_LEG)
        self.SetMotor(LEFT_HIP_PITCH, HIP_MAX * s_sx, *GAINS_LEG)
        self.SetMotor(LEFT_KNEE, KNEE_MAX * s_sx, *GAINS_LEG)
        #self.SetMotor(RIGHT_ELBOW, wave_elbow, 30.0, 1.0)
        self.SetMotor(LEFT_WRIST_ROLL_JOIN, wave_elbow, 30.0, 1.0)

        self.low_cmd.crc = self.crc.Crc(self.low_cmd)
        self.pub.Write(self.low_cmd)


if __name__ == "__main__":
    input("Premi Invio per avviare (il simulatore deve essere gia' in esecuzione)...")
    ChannelFactoryInitialize(1, "lo")   # stesso dominio e interfaccia di config.py
    ex = LegExample()
    ex.Init()
    ex.Start()
