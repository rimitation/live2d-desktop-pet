#!/usr/bin/env python3
"""Build viewer layers from a character illustration + expression variants.

Inputs (all the same canvas size, character on a plain white background):
  base         normal expression
  eyes-closed  same illustration with eyes closed
  mouth-small  same illustration with mouth slightly open
  mouth-open   same illustration with mouth open

The variants do not need to be pixel-identical outside the face: only a
feathered elliptical patch around the eye / mouth is taken from each
variant and composited over the base image by the viewer.

Outputs (into --out, default viewer/layers):
  character.png, patch_eyes_closed.png, patch_mouth_small.png,
  patch_mouth_open.png, meta.json (canvas size + patch positions)

Eye and mouth positions are auto-detected by default:
  - eye:   largest pink/reddish iris-like region in the right half
  - mouth: darkest wide horizontal line in the lower-middle face region
These heuristics were tuned for one illustration; if detection lands in
the wrong place, pass explicit coordinates with --eye X,Y / --mouth X,Y
(pixel coordinates in the input image). The script prints what it found.

--keep-region X0,Y0,X1,Y1 protects a rectangle (e.g. a white shirt) from
being removed as background. Repeatable.

Requirements: numpy, Pillow, scipy  (pip install -r requirements.txt)
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage


def parse_xy(text):
    x, y = text.split(",")
    return int(x), int(y)


def parse_rect(text):
    return tuple(int(v) for v in text.split(","))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("base", help="base illustration (white background)")
    ap.add_argument("eyes_closed", help="variant: eyes closed")
    ap.add_argument("mouth_small", help="variant: mouth slightly open")
    ap.add_argument("mouth_open", help="variant: mouth open")
    ap.add_argument("--out", default=os.path.join("viewer", "layers"))
    ap.add_argument("--eye", type=parse_xy, default=None,
                    help="eye center X,Y (default: auto-detect)")
    ap.add_argument("--mouth", type=parse_xy, default=None,
                    help="mouth center X,Y (default: auto-detect)")
    ap.add_argument("--keep-region", type=parse_rect, action="append",
                    default=[], metavar="X0,Y0,X1,Y1",
                    help="rectangle to protect from background removal "
                         "(e.g. a white shirt); repeatable")
    args = ap.parse_args()

    base = Image.open(args.base).convert("RGB")
    eyes_closed = Image.open(args.eyes_closed).convert("RGB")
    mouth_small = Image.open(args.mouth_small).convert("RGB")
    mouth_open = Image.open(args.mouth_open).convert("RGB")
    W, H = base.size
    for name, img in [("eyes_closed", eyes_closed),
                      ("mouth_small", mouth_small),
                      ("mouth_open", mouth_open)]:
        if img.size != base.size:
            print(f"warning: {name} size {img.size} != base size {base.size}; "
                  "patches may misalign", file=sys.stderr)
    # scale factor relative to the 1600px canvas the heuristics were tuned on
    sx, sy = W / 1600.0, H / 1600.0

    a = np.asarray(base).astype(np.int16)
    R, G, B = a[..., 0], a[..., 1], a[..., 2]
    mn = a.min(axis=2)
    mx = a.max(axis=2)

    # --- background removal (white bg, enclosed holes removed) ---
    near_white = (mn > 238) & ((mx - mn) < 18)
    lab, _n = ndimage.label(near_white)
    border = set(np.unique(np.concatenate(
        [lab[0, :], lab[-1, :], lab[:, 0], lab[:, -1]]))) - {0}
    bg = np.isin(lab, list(border))
    pure = (mn > 250) & ((mx - mn) < 8)
    plab, pn = ndimage.label(pure)
    sizes = ndimage.sum(pure, plab, range(1, pn + 1)) if pn else []
    for i in range(1, pn + 1):
        if sizes[i - 1] < 250 * sx * sy:
            continue
        ys, xs = np.where(plab == i)
        if xs.min() == 0 and ys.min() == 0:
            continue
        cx, cy = xs.mean(), ys.mean()
        if any(x0 <= cx <= x1 and y0 <= cy <= y1
               for x0, y0, x1, y1 in args.keep_region):
            continue  # protected region (e.g. white shirt)
        bg |= ndimage.binary_dilation(plab == i, iterations=6) & near_white
    alpha = np.where(bg, 0, 255).astype(np.uint8)
    alpha = ndimage.binary_erosion(alpha > 0, iterations=1).astype(np.uint8) * 255
    alpha_img = Image.fromarray(alpha).filter(ImageFilter.GaussianBlur(0.8))
    char = base.convert("RGBA")
    char.putalpha(alpha_img)
    bbox = alpha_img.getbbox()
    pad = 16
    bbox = (max(0, bbox[0] - pad), max(0, bbox[1] - pad),
            min(W, bbox[2] + pad), min(H, bbox[3] + pad))
    print("bbox", bbox)
    char_c = char.crop(bbox)
    ox, oy = bbox[0], bbox[1]

    # --- locate eye and mouth ---
    if args.eye:
        eye_c = args.eye
    else:
        iris = (R > 165) & (R - G > 18) & (B > 110) & (G < 205)
        iris[:, :W // 2] = False
        lab, n = ndimage.label(iris)
        if n == 0:
            raise SystemExit("eye auto-detection failed; pass --eye X,Y")
        sizes = ndimage.sum(iris, lab, range(1, n + 1))
        iris = lab == (np.argmax(sizes) + 1)
        ys, xs = np.where(iris)
        eye_c = (int(xs.mean()), int(ys.mean()))
        print("eye center (auto)", eye_c)
    if args.mouth:
        mouth_c = args.mouth
    else:
        reg = np.zeros((H, W), bool)
        reg[int(870 * sy):int(1000 * sy), int(670 * sx):int(920 * sx)] = True
        dark = reg & (mx < 120)
        lab, n = ndimage.label(dark)
        best, best_score = None, -1
        for i in range(1, n + 1):
            ys, xs = np.where(lab == i)
            w, h = xs.max() - xs.min(), ys.max() - ys.min()
            if w > 60 * sx and w > h * 2 and len(xs) > best_score:
                best, best_score = i, len(xs)
        if best is None:
            raise SystemExit("mouth auto-detection failed; pass --mouth X,Y")
        ys, xs = np.where(lab == best)
        mouth_c = (int(xs.mean()), int(ys.mean()))
        print("mouth center (auto)", mouth_c)

    def patch(src_img, center, rx, ry):
        """Feathered elliptical patch, in cropped-char coordinates."""
        cx, cy = center
        x0, y0, x1, y1 = cx - rx, cy - ry, cx + rx, cy + ry
        img = src_img.crop((x0, y0, x1, y1)).convert("RGBA")
        yy, xx = np.mgrid[0:2 * ry, 0:2 * rx]
        ell = ((xx - rx) / rx) ** 2 + ((yy - ry) / ry) ** 2
        al = np.clip((1 - ell) * 5, 0, 1) * 255
        img.putalpha(Image.fromarray(al.astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(2)))
        return img, (int(x0 - ox), int(y0 - oy))

    eye_patch, eye_pos = patch(eyes_closed, eye_c,
                               int(150 * sx), int(105 * sy))
    ms_patch, ms_pos = patch(mouth_small, mouth_c,
                             int(130 * sx), int(85 * sy))
    mo_patch, mo_pos = patch(mouth_open, mouth_c,
                             int(130 * sx), int(95 * sy))

    os.makedirs(args.out, exist_ok=True)
    char_c.save(os.path.join(args.out, "character.png"))
    eye_patch.save(os.path.join(args.out, "patch_eyes_closed.png"))
    ms_patch.save(os.path.join(args.out, "patch_mouth_small.png"))
    mo_patch.save(os.path.join(args.out, "patch_mouth_open.png"))
    meta = {"canvas": list(char_c.size), "eye_pos": eye_pos,
            "mouth_small_pos": ms_pos, "mouth_open_pos": mo_pos}
    with open(os.path.join(args.out, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=1)
    print(meta)
    print(f"layers written to {args.out}")


if __name__ == "__main__":
    main()
