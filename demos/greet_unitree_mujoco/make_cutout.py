"""Ricava da una foto il ritaglio (PNG con sfondo trasparente) di una persona a figura intera,
da usare come "cartello" nella scena MuJoCo.

Uso:  python make_cutout.py [foto.jpg] [--out assets/person_cutout.png]
Senza argomenti usa l'immagine di prova inclusa in ultralytics (bus.jpg) e sceglie la persona
piu' a sinistra tra quelle intere. ATTENZIONE: quella foto ritrae persone vere: serve solo come prova locale.
Per la demo col cliente usare una foto di una persona che ha dato il consenso.
"""
import argparse
import os
from pathlib import Path

import cv2
import numpy as np
import ultralytics
from ultralytics import YOLO

HERE = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image", nargs="?", default=os.path.join(os.path.dirname(ultralytics.__file__), "assets", "bus.jpg"))
    ap.add_argument("--out", default=str(HERE / "assets" / "person_cutout.png"))
    ap.add_argument("--index", type=int, default=None, help="quale persona (ordinata da sinistra); default: la prima a figura intera")
    args = ap.parse_args()

    img = cv2.imread(args.image)
    H, W = img.shape[:2]
    model = YOLO(str(HERE / "weights" / "yolo11n-seg.pt"))
    res = model(img, verbose=False, conf=0.4, classes=[0])[0]
    if res.masks is None or len(res.boxes) == 0:
        raise SystemExit("nessuna persona trovata")
    cands = []
    for i, box in enumerate(res.boxes.xyxy.cpu().numpy()):
        x0, y0, x1, y1 = box
        cands.append((x0, i, box))
        print("persona %d: box x[%.0f,%.0f] y[%.0f,%.0f] conf %.2f" % (len(cands) - 1, x0, x1, y0, y1, float(res.boxes.conf[i])))
    cands.sort(key=lambda c: c[0])
    # "intera": non tocca i bordi dell'immagine
    whole = [c for c in cands if c[2][0] > 5 and c[2][2] < W - 5 and c[2][1] > 5 and c[2][3] < H - 5]
    chosen = cands[args.index] if args.index is not None else (whole[0] if whole else cands[0])
    i, box = chosen[1], chosen[2]
    mask = res.masks.data[i].cpu().numpy()
    mask = cv2.resize(mask, (W, H), interpolation=cv2.INTER_LINEAR)
    alpha = (mask > 0.5).astype(np.uint8) * 255
    alpha = cv2.GaussianBlur(alpha, (5, 5), 0)
    rgba = np.dstack([img, alpha])
    x0, y0, x1, y1 = [int(v) for v in box]
    pad = 4
    crop = rgba[max(0, y0 - pad):min(H, y1 + pad), max(0, x0 - pad):min(W, x1 + pad)]
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(args.out, crop)
    print("scritto", args.out, "dimensioni (alt x larg):", crop.shape[:2])


if __name__ == "__main__":
    main()
