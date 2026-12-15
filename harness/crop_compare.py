"""Side-by-side crop of the region where a tool's page differs from a reference page.

Usage: python harness/crop_compare.py <doc> <page> <tool> [<tool> ...] [--ref pyhwpx] [--scale 2]
Writes renders/_compare/<doc>_p<page>.png: one row per tool, reference on the left.
The crop box is the union of all differences against the reference (plus a margin).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent


def page(tool: str, doc: str, no: int) -> Image.Image | None:
    p = ROOT / "renders" / tool / doc / f"p{no:03d}.png"
    return Image.open(p).convert("RGB") if p.exists() else None


def main() -> None:
    opts = {sys.argv[i]: sys.argv[i + 1] for i in range(len(sys.argv) - 1) if sys.argv[i].startswith("--")}
    skip = {i + 1 for i in range(len(sys.argv)) if sys.argv[i].startswith("--")}
    args = [a for i, a in enumerate(sys.argv) if i > 0 and i not in skip and not a.startswith("--")]
    doc, no, tools = args[0], int(args[1]), args[2:]
    ref_tool = opts.get("--ref", "pyhwpx")
    scale = float(opts.get("--scale", 2))
    ref = page(ref_tool, doc, no)
    if ref is None:
        raise SystemExit(f"no reference page for {ref_tool}/{doc} p{no}")
    imgs = {t: page(t, doc, no) for t in tools}
    ra = np.asarray(ref).astype(int)
    box = None
    for t, im in imgs.items():
        if im is None or im.size != ref.size:
            continue
        diff = np.abs(np.asarray(im).astype(int) - ra).max(axis=2) > 24
        ys, xs = np.where(diff)
        if len(xs) == 0:
            continue
        b = (xs.min(), ys.min(), xs.max(), ys.max())
        box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
    if box is None:
        print("no pixel difference on this page")
        box = (0, 0, ref.width - 1, ref.height - 1)
    m = 12
    box = (max(0, box[0] - m), max(0, box[1] - m), min(ref.width, box[2] + m), min(ref.height, box[3] + m))
    if "--box" in opts:
        box = tuple(int(v) for v in opts["--box"].split(","))
    w, h = int((box[2] - box[0]) * scale), int((box[3] - box[1]) * scale)
    label_h = 18
    rows = [(ref_tool + " (Hangul typed)", ref)] + [(t, im) for t, im in imgs.items()]
    sheet = Image.new("RGB", (w, (h + label_h) * len(rows)), "white")
    draw = ImageDraw.Draw(sheet)
    for i, (name, im) in enumerate(rows):
        y = i * (h + label_h)
        draw.rectangle([0, y, w, y + label_h], fill="#222222")
        draw.text((4, y + 3), name if im is not None else name + " (no page)", fill="white")
        if im is not None:
            sheet.paste(im.crop(box).resize((w, h), Image.LANCZOS), (0, y + label_h))
    out = ROOT / "renders" / "_compare" / f"{doc}_p{no:03d}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print(out, sheet.size, "box", box)


if __name__ == "__main__":
    main()
