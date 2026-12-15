"""Second verification pass: alternate outputs (other formats, follow-up files, regression files).

Files whose stem equals the document id are copied under a distinct name first, so the
primary verification result (outputs/<tool>/verify/<doc>.json) is never overwritten.
Run serially: only one Hangul job may run at a time.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# (tool, doc, source file relative to ROOT, name to verify under)
JOBS = [
    ("rhwp", "A", "outputs/rhwp/A_plus.hwp", None),
    ("rhwp", "A", "outputs/rhwp/A_mcp.hwp", None),
    ("rhwp", "A", "outputs/rhwp/A_image_float.hwp", None),
    ("rhwp", "E", "outputs/rhwp/regress_split.hwp", None),
    ("rhwp", "E", "outputs/rhwp/regress_insertpara.hwp", None),
    ("kordoc", "D1", "outputs/kordoc/D1.hwpx", "D1_rewrite.hwpx"),
    ("kordoc", "D2", "outputs/kordoc/D2.hwpx", "D2_rewrite.hwpx"),
    ("kordoc", "A", "outputs/kordoc/mcp/A.fill_form.hwpx", "A_fillform.hwpx"),
    ("kordoc", "B", "outputs/kordoc/mcp/B.fill_form.hwpx", "B_fillform.hwpx"),
    ("python-hwpx", "A", "tools/python-hwpx/work/experimental_hwp/A.hwp", "A_exphwp.hwp"),
    ("python-hwpx", "B", "tools/python-hwpx/work/experimental_hwp/B.hwp", "B_exphwp.hwp"),
    ("python-hwpx", "D1", "tools/python-hwpx/work/experimental_hwp/D1.hwp", "D1_exphwp.hwp"),
    ("python-hwpx", "D2", "tools/python-hwpx/work/experimental_hwp/D2.hwp", "D2_exphwp.hwp"),
    ("python-hwpx", "E", "tools/python-hwpx/work/experimental_hwp/E.hwp", "E_exphwp.hwp"),
    ("python-hwpx", "D1", "tools/python-hwpx/work/variants/D1.hwpx", "D1_below.hwpx"),
    ("hwp-mcp", "B", "tools/hwp-mcp/work/B_direct_partial.hwp", "B_direct.hwp"),
]


def main() -> None:
    only = set(sys.argv[1:])
    for tool, doc, src, name in JOBS:
        if only and tool not in only:
            continue
        src_path = ROOT / src
        if not src_path.exists():
            print(tool, doc, src, "missing", flush=True)
            continue
        target = src_path
        if name:
            target = ROOT / "outputs" / tool / "alt" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src_path, target)
        try:
            subprocess.run([sys.executable, str(ROOT / "harness" / "verify.py"), tool, doc, str(target)],
                           timeout=900, check=False)
        except subprocess.TimeoutExpired:
            print(tool, doc, src, "TIMEOUT", flush=True)


if __name__ == "__main__":
    main()
