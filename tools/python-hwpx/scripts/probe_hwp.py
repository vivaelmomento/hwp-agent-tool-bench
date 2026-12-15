"""Probe python-hwpx's own HWP 5.0 reader on the .hwp inputs: open time, conversion report, table agreement with dumps."""
import json
import sys
import time
import warnings
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
ROOT = Path(__file__).resolve().parents[3]

from hwpx import HwpxDocument  # noqa: E402


def norm(s):
    return " ".join((s or "").split())


def compare(tables, dump_tables, prefix=""):
    bad = 0
    if len(tables) != len(dump_tables):
        print(f"  {prefix}table count {len(tables)} vs dump {len(dump_tables)}")
    for i, (t, d) in enumerate(zip(tables, dump_tables)):
        if t.row_count != d["rows"] or t.column_count != d["cols"]:
            print(f"  {prefix}shape mismatch table {i}: {(t.row_count, t.column_count)} vs {(d['rows'], d['cols'])}")
            bad += 1
            continue
        for c in d["cells"]:
            cell = t.cell(c["row"], c["col"])
            if norm(cell.text) != norm(c["text"]):
                print(f"  {prefix}text mismatch t{i} r{c['row']} c{c['col']}: {cell.text[:50]!r} vs {c['text'][:50]!r}")
                bad += 1
                break
            for k, nd in enumerate(c.get("nested", [])):
                inner = cell.tables
                if k >= len(inner):
                    print(f"  {prefix}nested missing t{i} r{c['row']} c{c['col']} #{k}")
                    bad += 1
                    continue
                bad += compare([inner[k]], [nd], prefix=f"{prefix}t{i}r{c['row']}c{c['col']}n{k}/")
    return bad


for name in ("A_form", "B_blank", "D1_summary", "D2_career", "E_plan"):
    src = ROOT / "inputs" / f"{name}.hwp"
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        t0 = time.perf_counter()
        try:
            doc = HwpxDocument.open(src)
        except Exception as exc:  # report and continue
            print(name, "OPEN FAILED", type(exc).__name__, exc)
            continue
        t1 = time.perf_counter()
    rep = doc.conversion_report
    print(f"{name}: open {t1 - t0:.2f}s, tables {len(doc.tables.all)}, warnings {len(caught)}")
    for w in caught[:5]:
        print("   warn:", str(w.message)[:200])
    if rep is not None:
        print("   conversion_report unconverted:", dict(rep.unconverted), "dropped:", dict(rep.dropped))
    dump_path = ROOT / "inputs" / "dump" / f"{name}.tables.json"
    if dump_path.exists():
        d = json.loads(dump_path.read_text(encoding="utf-8"))["tables"]
        print("   mismatches vs dump:", compare(list(doc.tables.all), d))
