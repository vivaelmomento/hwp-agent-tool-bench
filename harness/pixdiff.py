"""PDF -> PNG render and per-page pixel comparison.

Usage:
  python harness/pixdiff.py render <pdf> <out_prefix> [dpi]
  python harness/pixdiff.py diff <pdf_a> <pdf_b> <out_dir> [dpi]

A pixel counts as changed when any channel differs by more than TOL levels.
The diff command prints JSON: page counts and changed-pixel ratio per page,
and writes a side-by-side image for every page whose ratio exceeds NOISE.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import fitz
import numpy as np
from PIL import Image

DPI = 110
TOL = 24          # per-channel level difference treated as identical
NOISE = 0.00002   # ratio below this is reported as unchanged


def page_image(page, dpi: int) -> np.ndarray:
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)


def render(pdf: str, prefix: str, dpi: int = DPI) -> int:
    doc = fitz.open(pdf)
    Path(prefix).parent.mkdir(parents=True, exist_ok=True)
    for i, page in enumerate(doc, 1):
        Image.fromarray(page_image(page, dpi)).save(f"{prefix}_p{i:03d}.png")
    return len(doc)


def bbox_of(mask: np.ndarray):
    ys, xs = np.where(mask)
    if len(ys) == 0:
        return None
    return [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]


def diff(pdf_a: str, pdf_b: str, out_dir: str | None, dpi: int = DPI) -> dict:
    a, b = fitz.open(pdf_a), fitz.open(pdf_b)
    res = {"pages_a": len(a), "pages_b": len(b), "pages": []}
    if out_dir:
        Path(out_dir).mkdir(parents=True, exist_ok=True)
    for i in range(min(len(a), len(b))):
        ia, ib = page_image(a[i], dpi), page_image(b[i], dpi)
        entry = {"page": i + 1}
        if ia.shape != ib.shape:
            entry["size_mismatch"] = [list(ia.shape), list(ib.shape)]
            h, w = min(ia.shape[0], ib.shape[0]), min(ia.shape[1], ib.shape[1])
            ia, ib = ia[:h, :w], ib[:h, :w]
        mask = (np.abs(ia.astype(np.int16) - ib.astype(np.int16)) > TOL).any(axis=2)
        ratio = float(mask.mean())
        entry["ratio"] = round(ratio, 6)
        entry["changed"] = ratio > NOISE
        entry["bbox"] = bbox_of(mask)
        if out_dir and entry["changed"]:
            red = ib.copy()
            red[mask] = [255, 0, 0]
            side = np.concatenate([ia, ib, red], axis=1)
            Image.fromarray(side).save(Path(out_dir) / f"diff_p{i + 1:03d}.png")
        res["pages"].append(entry)
    res["changed_pages"] = [p["page"] for p in res["pages"] if p["changed"]]
    return res


def main() -> None:
    cmd = sys.argv[1]
    if cmd == "render":
        dpi = int(sys.argv[4]) if len(sys.argv) > 4 else DPI
        print(render(sys.argv[2], sys.argv[3], dpi))
    elif cmd == "diff":
        dpi = int(sys.argv[5]) if len(sys.argv) > 5 else DPI
        print(json.dumps(diff(sys.argv[2], sys.argv[3], sys.argv[4], dpi), ensure_ascii=False))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
