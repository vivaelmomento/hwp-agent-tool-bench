"""Baseline pass: open each input in Hangul, record pages/text, save PDF twice.

Usage: python harness/baseline.py [name ...]
Outputs: renders/base/<name>.pdf, <name>.r2.pdf, <name>.txt, baseline.json
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from hwpsess import Session, dump_json  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
INPUTS = ROOT / "inputs"
BASE = ROOT / "renders" / "base"


def main() -> None:
    names = sys.argv[1:] or [p.name for p in sorted(INPUTS.iterdir()) if p.suffix in (".hwp", ".hwpx")]
    BASE.mkdir(parents=True, exist_ok=True)
    report = {}
    for name in names:
        src = INPUTS / name
        stem = src.stem
        sess = Session()
        try:
            t0 = time.time()
            info = sess.open_checked(src)
            if info["opened"]:
                txt = sess.text()
                (BASE / f"{stem}.txt").write_text(txt, encoding="utf-8")
                info["chars"] = len(txt)
                info["pdf_s"] = sess.save_pdf(BASE / f"{stem}.pdf")
                info["pdf2_s"] = sess.save_pdf(BASE / f"{stem}.r2.pdf")
            info["total_s"] = round(time.time() - t0, 2)
        except Exception as exc:
            info = {"error": repr(exc)}
        finally:
            sess.close_doc()
            sess.quit()
        report[name] = info
        print(name, info, flush=True)
    dump_json(report, BASE / "baseline.json")


if __name__ == "__main__":
    main()
