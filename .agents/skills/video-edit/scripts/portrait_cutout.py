#!/usr/bin/env python3
"""Background removal for a portrait: Apple Vision mask + edge clean-up -> transparent PNG (macOS).

  portrait_cutout.py in.png out.png [--size 2048] [--crop-margin 45]

Steps: upscale -> person mask -> tighten and soften alpha -> un-mix the old backdrop colour from edge pixels
(C = aF + (1-a)B) -> pull edge colour toward interior colour -> neutralise coloured fringe on dark hair/cloth.
Result is cropped to the subject box (+margin on the sides, flat at the bottom). Always look at the result on a light
AND a dark background, zoomed on the hair edge, before using it. Prints JSON {out, bbox, size}."""
import argparse, json, os, subprocess, sys, tempfile
import numpy as np
from PIL import Image, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _swift import tool

def blur(x, r):
    return np.asarray(Image.fromarray(np.clip(x, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r))).astype(np.float32)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src"); ap.add_argument("out")
    ap.add_argument("--size", type=int, default=2048, help="working square size (input is resized to this)")
    ap.add_argument("--crop-margin", type=int, default=45)
    a = ap.parse_args()
    im = Image.open(a.src).convert("RGB").resize((a.size, a.size), Image.LANCZOS)
    tmp = tempfile.mkdtemp(prefix="cutout_")
    inp, mp = os.path.join(tmp, "in.png"), os.path.join(tmp, "mask.png")
    im.save(inp)
    subprocess.run([tool("person_mask"), inp, mp], check=True, capture_output=True)
    m = Image.open(mp).convert("L")
    A = np.asarray(m.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.GaussianBlur(1.6))).astype(np.float32) / 255
    A = np.clip((A - 0.08) / 0.84, 0, 1)
    C = np.asarray(im).astype(np.float32)
    bgm = (np.asarray(m.filter(ImageFilter.MaxFilter(15))).astype(np.float32) / 255 < 0.02).astype(np.float32)
    B = np.stack([blur(C[..., i] * bgm, 40) for i in range(3)], -1) / (blur(bgm * 255, 40)[..., None] / 255 + 1e-4)
    al = np.maximum(A, 1e-3)[..., None]
    F = np.where((A[..., None] > 0.02) & (A[..., None] < 0.98), (C - (1 - al) * B) / al, C)
    inner = (np.asarray(m.filter(ImageFilter.MinFilter(21))).astype(np.float32) / 255 > 0.5).astype(np.float32)
    I = np.stack([blur(C[..., i] * inner, 10) for i in range(3)], -1) / (blur(inner * 255, 10)[..., None] / 255 + 1e-4)
    k = np.minimum((blur(((A > 0.02) & (A < 0.98)).astype(np.float32) * 255, 3) / 255)[..., None] * 2, 1)
    F = np.clip(F * (1 - 0.6 * k) + I * 0.6 * k, 0, 255)
    a8 = (A * 255).astype(np.uint8)
    band = ((np.asarray(Image.fromarray(a8).filter(ImageFilter.MaxFilter(25))) > 10) &
            (np.asarray(Image.fromarray(a8).filter(ImageFilter.MinFilter(25))) < 245)).astype(np.uint8) * 255
    w = (blur(band, 6) / 255)[..., None]; lum = F.mean(-1, keepdims=True)
    w = w * np.maximum(np.clip((110 - lum) / 60, 0, 1), 0.55 * (lum < 150))
    F = F * (1 - w) + np.repeat(lum * 0.92, 3, axis=2) * w
    img = Image.fromarray(np.dstack([F, A[..., None] * 255]).clip(0, 255).astype(np.uint8), "RGBA")
    x0, y0, x1, y1 = img.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    m_ = a.crop_margin
    img = img.crop((max(0, x0 - m_), max(0, y0 - 10), min(a.size, x1 + m_), y1))
    img.save(a.out, optimize=True)
    print(json.dumps({"out": a.out, "bbox": [x0, y0, x1, y1], "size": list(img.size)}))
main()
