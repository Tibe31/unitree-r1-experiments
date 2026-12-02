"""Costruisce la scena MuJoCo della demo "saluta la persona":
robot R1 sospeso (bacino fissato al mondo), camera sulla testa, camera panoramica,
e (a scelta) una persona fatta di forme semplici oppure degli oggetti-esca.

Nessun file di Unitree viene modificato: tutto avviene in memoria con MjSpec.
"""
from pathlib import Path

import mujoco
import numpy as np

R1_SCENE = Path.home() / "workspace/unitree_mujoco/unitree_robots/r1/scene.xml"

SUSPEND_LIFT = 0.12          # m: di quanto si solleva il bacino rispetto alla posa in piedi (piedi staccati da terra)
PELVIS_STAND_Z = 0.74        # m: quota del bacino in piedi (dal modello)
# m, nel sistema di torso_link: STIMA, la posizione della camera vera non e' nota. La mesh della testa arriva a x = 0,086
# (misurato): la camera sta subito davanti, altrimenti vedrebbe l'interno della testa.
HEAD_CAM_POS = (0.095, 0.0, 0.37)
HEAD_CAM_FOVY = 75.0         # gradi (verticale). La camera vera ha 124 gradi ma MuJoCo e' a foro stenopeico: approssimazione
PERSON_DIST = 2.2            # m davanti al robot
IMG_H, IMG_W = 480, 640


def quat_z_to_vec(v):
    q = np.zeros(4)
    mujoco.mju_quatZ2Vec(q, np.asarray(v, dtype=float))
    return q


def quat_from_axes(x_axis, y_axis, z_axis):
    mat = np.stack([x_axis, y_axis, z_axis], axis=1).reshape(9)
    q = np.zeros(4)
    mujoco.mju_mat2Quat(q, mat)
    return q


def add_capsule(body, p0, p1, r, rgba):
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = p1 - p0
    g = body.add_geom()
    g.type = mujoco.mjtGeom.mjGEOM_CAPSULE
    g.size = [r, np.linalg.norm(d) / 2, 0]
    g.pos = (p0 + p1) / 2
    g.quat = quat_z_to_vec(d / np.linalg.norm(d))
    g.rgba = rgba
    g.contype = 0
    g.conaffinity = 0
    return g


def add_shape(body, kind, pos, size, rgba):
    g = body.add_geom()
    g.type = kind
    g.size = list(size) + [0] * (3 - len(size))
    g.pos = pos
    g.rgba = rgba
    g.contype = 0
    g.conaffinity = 0
    return g


SKIN = [0.87, 0.68, 0.55, 1]
SKIN_D = [0.75, 0.55, 0.45, 1]
HAIR = [0.15, 0.10, 0.07, 1]
SHIRT = [0.75, 0.15, 0.15, 1]
JEANS = [0.15, 0.25, 0.50, 1]
SHOE = [0.10, 0.10, 0.10, 1]
WHITE = [0.95, 0.95, 0.95, 1]
BLACK = [0.02, 0.02, 0.02, 1]


def add_person(spec, start_pos):
    """Persona stilizzata alta circa 1,72 m, con il fronte verso -x (cioe' verso il robot).
    E' un corpo `mocap`: si sposta scrivendo data.mocap_pos, senza fisica."""
    body = spec.worldbody.add_body()
    body.name = "person"
    body.mocap = True
    body.pos = start_pos
    body.quat = [0, 0, 0, 1]          # rotazione di 180 gradi attorno a z: il "davanti" locale (+x) guarda -x
    E, S = mujoco.mjtGeom.mjGEOM_ELLIPSOID, mujoco.mjtGeom.mjGEOM_SPHERE
    # testa e volto
    add_shape(body, E, [0, 0, 1.62], [0.085, 0.075, 0.105], SKIN)
    add_shape(body, E, [-0.015, 0, 1.655], [0.09, 0.08, 0.09], HAIR)
    for s in (+1, -1):
        add_shape(body, S, [0.072, s * 0.03, 1.64], [0.011], WHITE)
        add_shape(body, S, [0.081, s * 0.03, 1.64], [0.006], BLACK)
    add_shape(body, S, [0.085, 0, 1.61], [0.012], SKIN_D)
    add_capsule(body, [0.078, -0.02, 1.575], [0.078, 0.02, 1.575], 0.006, [0.65, 0.2, 0.2, 1])
    add_capsule(body, [0, 0, 1.50], [0, 0, 1.56], 0.04, SKIN)
    # busto e bacino
    add_shape(body, E, [0, 0, 1.20], [0.11, 0.19, 0.30], SHIRT)
    add_shape(body, E, [0, 0, 0.93], [0.11, 0.17, 0.12], JEANS)
    for s in (+1, -1):
        add_capsule(body, [0, s * 0.09, 0.85], [0, s * 0.09, 0.10], 0.075, JEANS)      # gambe
        add_shape(body, mujoco.mjtGeom.mjGEOM_BOX, [0.05, s * 0.09, 0.04], [0.13, 0.06, 0.04], SHOE)
        add_capsule(body, [0, s * 0.23, 1.40], [0, s * 0.27, 1.12], 0.055, SHIRT)      # braccio
        add_capsule(body, [0, s * 0.27, 1.12], [0.03, s * 0.28, 0.88], 0.045, SKIN)    # avambraccio
        add_shape(body, S, [0.03, s * 0.285, 0.82], [0.045], SKIN)                     # mano
    return body


PERSON_IMAGE = Path(__file__).resolve().parent / "assets" / "person_cutout.png"
PERSON_HEIGHT = 1.75         # m: altezza del cartello con la foto


def add_photo_person(spec, start_pos, image=PERSON_IMAGE, height=PERSON_HEIGHT):
    """Persona "da foto": un cartello verticale sottile con il ritaglio di una persona (PNG con trasparenza),
    rivolto verso il robot. E' un corpo `mocap`, come il manichino. Serve perche' YOLO e' addestrato su foto vere."""
    import cv2
    im = cv2.imread(str(image), cv2.IMREAD_UNCHANGED)
    h_px, w_px = im.shape[:2]
    width = height * w_px / h_px
    # MuJoCo ignora la trasparenza della texture: la persona viene appoggiata su uno sfondo grigio uniforme
    a = im[..., 3:4].astype(np.float32) / 255.0
    flat = (im[..., :3] * a + 150 * (1 - a)).astype(np.uint8)
    tex_path = Path(image).with_name("person_texture.png")
    cv2.imwrite(str(tex_path), flat)
    tex = spec.add_texture()
    tex.name = "person_tex"
    tex.type = mujoco.mjtTexture.mjTEXTURE_2D
    tex.file = str(tex_path)
    mat = spec.add_material()
    mat.name = "person_mat"
    mat.textures[mujoco.mjtTextureRole.mjTEXROLE_RGB] = "person_tex"
    mat.rgba = [1, 1, 1, 1]
    mat.emission = 0.0
    body = spec.worldbody.add_body()
    body.name = "person"
    body.mocap = True
    body.pos = start_pos
    g = body.add_geom()
    g.type = mujoco.mjtGeom.mjGEOM_BOX
    g.size = [0.004, width / 2, height / 2]
    g.pos = [0, 0, height / 2]
    g.material = "person_mat"
    g.contype = 0
    g.conaffinity = 0
    return body


def add_decoys(spec):
    """Oggetti-esca (niente persone) per provare i falsi positivi: appendiabiti, sedia, pianta."""
    wb = spec.worldbody
    Cy, Bx, S = mujoco.mjtGeom.mjGEOM_CYLINDER, mujoco.mjtGeom.mjGEOM_BOX, mujoco.mjtGeom.mjGEOM_SPHERE
    # appendiabiti con "cappotto" appeso
    add_shape(wb, Cy, [PERSON_DIST, 0.0, 0.01], [0.22, 0.01], [0.2, 0.2, 0.2, 1])
    add_shape(wb, Cy, [PERSON_DIST, 0.0, 0.85], [0.02, 0.85], [0.3, 0.2, 0.1, 1])
    add_shape(wb, S, [PERSON_DIST, 0.0, 1.72], [0.05], [0.3, 0.2, 0.1, 1])
    add_shape(wb, mujoco.mjtGeom.mjGEOM_ELLIPSOID, [PERSON_DIST, 0.0, 1.30], [0.12, 0.22, 0.38], [0.2, 0.3, 0.2, 1])
    # sedia e pianta ai lati
    add_shape(wb, Bx, [PERSON_DIST - 0.3, -0.9, 0.22], [0.22, 0.22, 0.22], [0.5, 0.35, 0.2, 1])
    add_shape(wb, Bx, [PERSON_DIST - 0.5, -0.9, 0.60], [0.04, 0.22, 0.20], [0.5, 0.35, 0.2, 1])
    add_shape(wb, Cy, [PERSON_DIST, 1.0, 0.18], [0.16, 0.18], [0.5, 0.25, 0.15, 1])
    add_shape(wb, S, [PERSON_DIST, 1.0, 0.62], [0.30], [0.1, 0.45, 0.15, 1])


def look_at_quat(pos, target):
    f = np.asarray(target, float) - np.asarray(pos, float)
    f /= np.linalg.norm(f)
    right = np.cross(f, [0, 0, 1.0]); right /= np.linalg.norm(right)
    up = np.cross(right, f)
    return quat_from_axes(right, up, -f)       # la camera di MuJoCo guarda lungo il proprio asse -z


def build(scenario, person_start=(PERSON_DIST, -3.5, 0.0)):
    """scenario: 'persona' (cartello con foto) | 'manichino' (forme semplici) | 'vuota' | 'oggetti'. Restituisce (model, data)."""
    spec = mujoco.MjSpec.from_file(str(R1_SCENE))
    # 1) robot sospeso: via il giunto libero del bacino, bacino sollevato e fisso al mondo
    for j in list(spec.joints):
        if j.type == mujoco.mjtJoint.mjJNT_FREE:
            spec.delete(j)
    spec.body("pelvis").pos = [0, 0, PELVIS_STAND_Z + SUSPEND_LIFT]
    # 2) camera sulla testa: guarda in avanti (+x del robot), "su" = +z
    x_axis, y_axis = np.array([0, -1.0, 0]), np.array([0, 0, 1.0])
    cam = spec.body("torso_link").add_camera()
    cam.name = "head_cam"
    cam.pos = HEAD_CAM_POS
    cam.quat = quat_from_axes(x_axis, y_axis, np.cross(x_axis, y_axis))
    cam.fovy = HEAD_CAM_FOVY
    # 3) camera panoramica laterale, solo per vedere la scena
    ov = spec.worldbody.add_camera()
    ov.name = "overview"
    ov.pos = [PERSON_DIST / 2, -4.2, 1.6]
    ov.quat = look_at_quat(ov.pos, [PERSON_DIST / 2, 0, 0.95])
    ov.fovy = 45
    cu = spec.worldbody.add_camera()          # vista dal davanti, un po' di lato, per controllare il saluto
    cu.name = "closeup"
    cu.pos = [1.6, -0.7, 1.35]
    cu.quat = look_at_quat(cu.pos, [0.0, 0.0, 1.1])
    cu.fovy = 50
    # 4) contenuto della scena
    if scenario == "persona":
        add_photo_person(spec, list(person_start))
    elif scenario == "manichino":
        add_person(spec, list(person_start))
    elif scenario == "oggetti":
        add_decoys(spec)
    elif scenario != "vuota":
        raise ValueError(scenario)
    model = spec.compile()
    return model, mujoco.MjData(model)
