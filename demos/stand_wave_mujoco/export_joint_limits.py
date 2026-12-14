"""Genera data/joint_limits.json: limiti di posizione e di coppia dei 24 giunti della policy, LETTI dal modello MuJoCo (non scritti a mano).
Si lancia una volta (serve MuJoCo); poi il controllore usa solo il file JSON, quindi non dipende da MuJoCo (importante per il robot vero).
ATTENZIONE: sono i limiti del MODELLO. I limiti del robot vero vanno chiesti a Unitree (non verificati)."""
import json  # scrittura
from pathlib import Path  # percorsi

import mujoco  # modello
import onnxruntime as ort  # per leggere l'elenco dei giunti della policy dai metadati

HERE = Path(__file__).resolve().parent  # cartella di questo file
SCENE = Path.home() / "workspace/unitree_mujoco/unitree_robots/r1/scene.xml"  # modello di Unitree

model = mujoco.MjModel.from_xml_path(str(SCENE))  # carico il modello
meta = ort.InferenceSession(str(HERE / "data" / "r1_policy_lungo1.onnx"), providers=["CPUExecutionProvider"]).get_modelmeta().custom_metadata_map  # metadati ONNX
names = meta["joint_names"].split(",")  # i 24 giunti della policy
out = {}  # risultato
for n in names:  # per ogni giunto
    j = model.joint(n).id  # indice del giunto
    assert model.jnt_limited[j] and model.jnt_actfrclimited[j], n  # entrambi i limiti devono esistere, altrimenti non e' un dato valido
    out[n] = {"range": [float(model.jnt_range[j][0]), float(model.jnt_range[j][1])], "torque": float(model.jnt_actfrcrange[j][1])}  # posizione (rad) e coppia (N*m)
(HERE / "data" / "joint_limits.json").write_text(json.dumps(out, indent=1))  # scrivo il file
print("scritti %d giunti in data/joint_limits.json" % len(out))  # conferma
