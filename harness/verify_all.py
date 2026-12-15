"""Runs verify.py for every tool output that exists (serially: one Hangul at a time).

Usage: python harness/verify_all.py [tool ...]
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ["hwpilot", "rhwp", "hwp-mcp", "kordoc", "python-hwpx",
         "extras/hwpx-mcp", "extras/hwpx-skill", "extras/hwpxskill"]
DOCS = {"A": ".hwp", "B": ".hwp", "D1": ".hwp", "D2": ".hwp", "E": ".hwp", "C": ".hwpx"}

for tool in sys.argv[1:] or TOOLS:
    for doc, ext in DOCS.items():
        folder = ROOT / "outputs" / tool
        primary = folder / f"{doc}{ext}"
        other = folder / f"{doc}{'.hwpx' if ext == '.hwp' else '.hwp'}"
        target = primary if primary.exists() else other if other.exists() else None
        if target is None:
            print(tool, doc, "no output", flush=True)
            continue
        r = subprocess.run([sys.executable, str(ROOT / "harness" / "verify.py"), tool, doc, str(target)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
        tail = (r.stdout.strip().splitlines() or [r.stderr.strip()[-300:]])[-1]
        print(tail, flush=True)
