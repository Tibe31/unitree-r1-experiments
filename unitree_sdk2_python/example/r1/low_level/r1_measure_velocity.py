"""Misura la velocita' reale del robot R1 in unitree_mujoco (passo B2). Solo ascolto: non invia comandi.

Legge due topic pubblicati dal bridge del simulatore (dominio 1, interfaccia "lo"):
  - rt/sportmodestate : posizione e velocita' del sito "imu" (sul pelvis) nel sistema del MONDO,
                        dai sensori frame_pos e frame_vel di R1_C++.xml;
  - rt/lowstate       : quaternione dell'IMU, da cui si ricava l'orientamento (yaw) del busto.
Con lo yaw si porta la velocita' dal mondo al sistema del robot (avanti / laterale), che e' il sistema
in cui la policy riceve il comando [vx, vy, wz].

Uso (con simulatore e controllore gia' avviati, ambiente di unitree_sdk2_python):
    python -u r1_measure_velocity.py --skip 5 --duration 20
"""
import argparse
import math
import time

import numpy as np

from unitree_sdk2py.core.channel import ChannelSubscriber, ChannelFactoryInitialize
from unitree_sdk2py.idl.unitree_go.msg.dds_ import SportModeState_
from unitree_sdk2py.idl.unitree_hg.msg.dds_ import LowState_


class Listener:
    def __init__(self):
        self.high = None
        self.low = None
        sub_h = ChannelSubscriber("rt/sportmodestate", SportModeState_)
        sub_h.Init(self._on_high, 10)
        sub_l = ChannelSubscriber("rt/lowstate", LowState_)
        sub_l.Init(self._on_low, 10)
        self._subs = (sub_h, sub_l)   # tenere i riferimenti, altrimenti le sottoscrizioni si chiudono

    def _on_high(self, msg):
        self.high = msg

    def _on_low(self, msg):
        self.low = msg


def yaw_from_quat(w, x, y, z):
    return math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))


def main():
    ap = argparse.ArgumentParser(description="Misura velocita' reale dell'R1 in unitree_mujoco (solo ascolto).")
    ap.add_argument("--duration", type=float, default=20.0, help="secondi di misura dopo --skip")
    ap.add_argument("--skip", type=float, default=5.0, help="secondi iniziali da scartare (transitorio dopo l'alzata o dopo il cambio di comando)")
    ap.add_argument("--rate", type=float, default=20.0, help="campioni al secondo")
    args = ap.parse_args()

    ChannelFactoryInitialize(1, "lo")
    ls = Listener()

    print("In attesa dei messaggi dal simulatore...", flush=True)
    while ls.high is None or ls.low is None:
        time.sleep(0.05)
    print("Ricevuti. Misuro: scarto %.1f s, poi %.1f s." % (args.skip, args.duration), flush=True)

    t0 = time.time()
    samples = []          # (t, x, y, z, v_fwd, v_lat, yaw, tilt)
    last_print = -1.0
    dt = 1.0 / args.rate
    try:
        while True:
            t = time.time() - t0
            if t > args.skip + args.duration:
                break
            h, l = ls.high, ls.low
            px, py, pz = h.position
            vx_w, vy_w, _ = h.velocity
            q = l.imu_state.quaternion          # w, x, y, z
            yaw = yaw_from_quat(*q)
            c, s = math.cos(yaw), math.sin(yaw)
            v_fwd = c * vx_w + s * vy_w          # componente lungo l'asse "avanti" del busto
            v_lat = -s * vx_w + c * vy_w         # componente laterale (positiva = verso sinistra)
            # inclinazione del busto: angolo tra l'asse z del busto e la verticale (0 = dritto)
            w, x, y, z = q
            tilt = math.degrees(math.acos(max(-1.0, min(1.0, 1 - 2 * (x * x + y * y)))))
            if t >= args.skip:
                samples.append((t, px, py, pz, v_fwd, v_lat, yaw, tilt))
            if t - last_print >= 1.0:
                last_print = t
                tag = "scarto" if t < args.skip else "misura"
                print("t=%5.1f [%s]  pos=(%6.2f %6.2f) z=%.2f  v_avanti=%+.3f  v_lat=%+.3f  yaw=%+6.1f deg  tilt=%4.1f deg"
                      % (t, tag, px, py, pz, v_fwd, v_lat, math.degrees(yaw), tilt), flush=True)
            time.sleep(dt)
    except KeyboardInterrupt:
        print("\nInterrotto: riassumo i campioni raccolti finora.")

    if len(samples) < 5:
        print("Troppi pochi campioni per un riassunto.")
        return
    a = np.array(samples)
    t, x, y, z, vf, vl, yaw, tilt = a.T
    # spostamento tra primo e ultimo campione, proiettato sulla direzione "avanti" iniziale del busto
    disp = np.array([x[-1] - x[0], y[-1] - y[0]])
    fwd0 = np.array([math.cos(yaw[0]), math.sin(yaw[0])])
    side0 = np.array([-math.sin(yaw[0]), math.cos(yaw[0])])
    wall = t[-1] - t[0]
    print("\n=== RIASSUNTO (%d campioni, %.1f s di orologio reale) ===" % (len(a), wall))
    print("velocita' avanti  : media %+.3f  mediana %+.3f  dev.std %.3f  (min %+.3f, max %+.3f) m/s" % (vf.mean(), np.median(vf), vf.std(), vf.min(), vf.max()))
    print("velocita' laterale: media %+.3f  dev.std %.3f m/s" % (vl.mean(), vl.std()))
    print("quota pelvis z    : media %.3f  min %.3f m" % (z.mean(), z.min()))
    print("inclinazione busto: media %.1f  max %.1f gradi" % (tilt.mean(), tilt.max()))
    print("spostamento       : %.2f m avanti, %.2f m di lato (rispetto alla direzione iniziale)" % (disp @ fwd0, disp @ side0))
    print("  controllo: spostamento / orologio reale = %.3f m/s (vale come velocita' solo se il simulatore va in tempo reale)" % ((disp @ fwd0) / wall))
    dyaw = math.degrees(math.atan2(math.sin(yaw[-1] - yaw[0]), math.cos(yaw[-1] - yaw[0])))
    print("rotazione netta   : %+.1f gradi tra primo e ultimo campione (indicativa: non conta i giri completi)" % dyaw)


if __name__ == "__main__":
    main()
