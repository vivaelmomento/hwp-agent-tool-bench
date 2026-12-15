"""High-zoom page renders (440 dpi = 4x the comparison renders) for the visual cell check.

Usage: python harness/zoom.py            # renders the fixed job list below
Output: renders/_zoom/<tool>/<doc>/p###.png  (read by crop_compare.py with tool = "_zoom/<tool>")
Runs serially; each file is opened in an own hidden Hangul instance.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hwpsess import Session  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DPI = 440
TOOLS = {
    "base": {"B": "inputs/B_blank.hwp", "C": "inputs/C_rfp.hwpx", "D1": "inputs/D1_summary.hwp"},
    "pyhwpx": {"B": "outputs/pyhwpx/B.hwp", "C": "outputs/pyhwpx/C.hwpx", "D1": "outputs/pyhwpx/D1.hwp"},
    "rhwp": {"B": "outputs/rhwp/B.hwp", "C": "outputs/rhwp/C.hwpx", "D1": "outputs/rhwp/D1.hwp"},
    "hwp-mcp": {"B": "outputs/hwp-mcp/B.hwp", "C": "outputs/hwp-mcp/C.hwpx", "D1": "outputs/hwp-mcp/D1.hwp"},
    "kordoc": {"B": "outputs/kordoc/B.hwp", "C": "outputs/kordoc/C.hwpx", "D1": "outputs/kordoc/D1.hwp"},
    "python-hwpx": {"B": "outputs/python-hwpx/B.hwpx", "C": "outputs/python-hwpx/C.hwpx",
                    "D1": "outputs/python-hwpx/D1.hwpx"},
}
PAGES = {"B": [1], "C": [64, 91, 93, 95], "D1": [1]}


def main() -> None:
    Image.MAX_IMAGE_PIXELS = None
    for tool, docs in TOOLS.items():
        for doc, rel in docs.items():
            out_dir = ROOT / "renders" / "_zoom" / tool / doc
            out_dir.mkdir(parents=True, exist_ok=True)
            sess = Session()
            try:
                info = sess.open_checked(ROOT / rel)
                if not info.get("opened"):
                    print(tool, doc, "not opened", flush=True)
                    continue
                raw = sess.hwp.hwp
                sess.hwp.HAction.Run("Cancel")
                sess.hwp.MovePos(2)
                for no in PAGES[doc]:
                    bmp = out_dir / f"p{no:03d}.bmp"
                    sess.guarded(lambda: raw.CreatePageImage(str(bmp), no - 1, DPI, 24, "bmp"), 120)
                    Image.open(bmp).convert("RGB").save(out_dir / f"p{no:03d}.png")
                    bmp.unlink()
                print(tool, doc, "ok", PAGES[doc], flush=True)
            except Exception as exc:
                print(tool, doc, "error", repr(exc), flush=True)
            finally:
                sess.close_doc()
                sess.quit()


if __name__ == "__main__":
    main()
