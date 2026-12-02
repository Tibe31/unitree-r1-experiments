"""Messaggio DDS per le immagini della camera simulata (nostro: l'argomento e il formato della camera vera NON sono noti).
Immagine compressa in JPEG, come farebbe un flusso video; `stamp` e' il tempo di simulazione, `wall` l'orologio reale
(serve a misurare il ritardo di trasporto fra simulatore e controllore, che girano sulla stessa macchina)."""
from dataclasses import dataclass  # @dataclass genera da sola __init__, __repr__ ecc. a partire dai campi dichiarati

from cyclonedds.idl import IdlStruct  # classe base: dice a CycloneDDS come trasformare la classe in byte da spedire
from cyclonedds.idl.types import float64, int32, sequence, uint8  # tipi "IDL" (descrizione dei dati indipendente dal linguaggio)

TOPIC_CAMERA = "rt/head_camera/jpeg"  # nome dell'argomento (topic) su cui il simulatore scrive e il controllore legge
TOPIC_ANNOTATED = "rt/head_camera/annotated"  # stesse immagini con i riquadri di YOLO e lo stato, scritte dal controllore per la finestrina


@dataclass  # trasforma la classe qui sotto in una "scatola di campi" con costruttore automatico
class CameraImage_(IdlStruct, typename="r1_experiments.msg.dds_.CameraImage_"):  # typename = nome del tipo visto da DDS
    stamp: float64  # tempo di SIMULAZIONE (secondi) in cui e' stata scattata l'immagine
    wall: float64  # orologio REALE (secondi, time.time()) alla pubblicazione: serve a misurare il ritardo di trasporto
    width: int32  # larghezza dell'immagine in pixel
    height: int32  # altezza dell'immagine in pixel
    jpeg: sequence[uint8]  # i byte del file JPEG: una lista di lunghezza variabile di interi 0-255
