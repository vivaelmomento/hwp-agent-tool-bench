"""Probe C_rfp.hwpx with python-hwpx: table count, coordinate agreement with the dump."""
import json
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
ROOT = Path(__file__).resolve().parents[3]

from hwpx import HwpxDocument  # noqa: E402

t0 = time.perf_counter()
doc = HwpxDocument.open(ROOT / "inputs" / "C_rfp.hwpx")
t1 = time.perf_counter()
tables = doc.tables.all
print(f"open {t1 - t0:.2f}s, top-level tables {len(tables)}, with_nested {len(doc.tables.with_nested)}")

dump = json.loads((ROOT / "inputs" / "dump" / "C_rfp.tables.json").read_text(encoding="utf-8"))["tables"]
mismatch = 0
for i, (t, d) in enumerate(zip(tables, dump)):
    if t.row_count != d["rows"] or t.column_count != d["cols"]:
        print("shape mismatch", i, (t.row_count, t.column_count), (d["rows"], d["cols"]))
        mismatch += 1
        continue
    for c in d["cells"]:
        cell = t.cell(c["row"], c["col"])
        if " ".join(cell.text.split()) != " ".join(c["text"].split()):
            mismatch += 1
            print("text mismatch", i, c["row"], c["col"], repr(cell.text[:60]), repr(c["text"][:60]))
            break
print("mismatched tables:", mismatch)

for ti in (100, 102, 104, 113, 68):
    t = tables[ti]
    print(ti, t.row_count, t.column_count, [repr(t.cell(0, c).text[:30]) for c in range(min(t.column_count, 4))])

t102 = tables[102]
cell = t102.cell(0, 0)
print("102 cell paragraphs:", [p.text[:40] for p in cell.paragraphs], "nested:", len(cell.tables))
t104 = tables[104]
n = t104.cell(2, 0).tables[0]
print("104 nested shape", n.row_count, n.column_count, repr(n.cell(0, 4).text), repr(n.cell(1, 4).text), n.cell(1, 4).span)
