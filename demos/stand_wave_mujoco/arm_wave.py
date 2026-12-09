"""Traiettoria del saluto con il braccio destro (solo matematica: non conosce ne' MuJoCo ne' DDS).
Il controllore la chiama a 200 Hz con "secondi dall'inizio del saluto" e riceve i bersagli dei giunti del braccio destro."""
import math  # seno per l'oscillazione del saluto


def smoothstep(x):  # curva 0 -> 1 con partenza e arrivo dolci (velocita' nulla agli estremi)
    x = min(max(x, 0.0), 1.0)  # limito x all'intervallo [0, 1]
    return x * x * (3.0 - 2.0 * x)  # polinomio 3x^2 - 2x^3


# --- Saluto con il braccio destro -------------------------------------------------------------------------------
RAISE_T, WAVE_T, LOWER_T = 0.8, 3.0, 0.8  # durata (s) di: alzata, saluto vero e proprio, abbassamento
WAVE_TOTAL = RAISE_T + WAVE_T + LOWER_T  # durata totale del saluto: 4,6 s
WAVE_HZ = 1.5  # frequenza dell'oscillazione (colpi al secondo)

# Posa alzata del braccio destro. Scelta provando 9 pose in simulazione e guardando le immagini: questa porta la mano
# a +0,22 m sopra la spalla (quota testa) e FUORI dal campo della camera della testa (altrimenti la mano la coprirebbe).
RAISED = {  # giunto -> angolo (rad) a braccio alzato
    "right_shoulder_pitch_joint": -2.2,  # spalla avanti/su (negativo = braccio in alto)
    "right_shoulder_roll_joint": -1.2,  # spalla di lato
    "right_shoulder_yaw_joint": 0.0,  # rotazione della spalla
    "right_elbow_joint": 0.9,  # gomito piegato
    "right_wrist_roll_joint": 0.0,  # polso
}


def wave_pose(default, tau):  # bersagli dei giunti del braccio destro a `tau` secondi dall'inizio del saluto
    if tau < 0 or tau > WAVE_TOTAL:  # fuori dal saluto
        return {}  # nessun bersaglio: restano sulla posa di default
    if tau < RAISE_T:  # fase 1: alzata
        a = smoothstep(tau / RAISE_T)  # 0 -> 1 dolce
    elif tau < RAISE_T + WAVE_T:  # fase 2: saluto
        a = 1.0  # braccio alzato del tutto
    else:  # fase 3: abbassamento
        a = 1.0 - smoothstep((tau - RAISE_T - WAVE_T) / LOWER_T)  # 1 -> 0 dolce
    out = {j: default[j] + a * (v - default[j]) for j, v in RAISED.items()}  # interpolo fra posa di default e posa alzata
    if RAISE_T <= tau < RAISE_T + WAVE_T:  # durante il saluto...
        w = math.sin(2 * math.pi * WAVE_HZ * (tau - RAISE_T))  # ...oscillazione sinusoidale a 1,5 Hz
        out["right_elbow_joint"] += 0.45 * w  # il gomito oscilla di +-0,45 rad
        out["right_wrist_roll_joint"] += 0.5 * w  # il polso di +-0,5 rad
    return out  # dizionario giunto -> bersaglio
