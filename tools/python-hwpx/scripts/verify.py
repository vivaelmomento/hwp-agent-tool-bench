"""Self-check with python-hwpx's own read API: reopen each output, check every op target and that no other
cell text changed versus the input (all tables, nested included).

Usage: .venv/Scripts/python -I scripts/verify.py
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
TOOL = Path(__file__).resolve().parents[1]
ROOT = TOOL.parents[1]
from hwpx import HwpxDocument  # noqa: E402

TASKS = json.loads((ROOT / "tasks" / "tasks.json").read_text(encoding="utf-8"))


def all_cells(doc):
    """{(path tuple): text} over every anchor cell of every table, nested included."""
    out = {}

    def walk(table, path):
        for pos in table.iter_grid():
            if not pos.is_anchor:
                continue
            key = path + ((pos.row, pos.column),)
            out[key] = pos.cell.text
            for k, inner in enumerate(pos.cell.tables):
                walk(inner, key + (("n", k),))

    for i, t in enumerate(doc.tables.all):
        walk(t, (("t", i),))
    return out


def key_for(op, row=None):
    path = (("t", op["table"]),)
    for hop in op.get("nested") or []:
        path += ((hop["row"], hop["col"]), ("n", hop["index"]))
    return path + ((op["row"] if row is None else row, op["col"]),)


def cell_text(doc, op):
    t = doc.tables.all[op["table"]]
    for hop in op.get("nested") or []:
        t = t.cell(hop["row"], hop["col"]).tables[hop["index"]]
    return t.cell(op["row"], op["col"]).text


summary = {}
for key in ("A", "B", "C", "D1", "D2", "E"):
    task = TASKS[key]
    src = ROOT / task["input"]
    out = ROOT / "outputs" / "python-hwpx" / Path(task["output"]).with_suffix(".hwpx").name
    before, after = HwpxDocument.open(src), HwpxDocument.open(out)
    problems, checked = [], 0
    targets = set()
    for idx, op in enumerate(task["ops"]):
        kind = op["op"]
        if key == "D1" and idx in (6, 7):
            # '계' row moved to row 8 by the later insert_row; checked by the D1 structure check below
            targets.add(key_for(op))
            checked += 1
            continue
        if kind == "set_cell":
            got = cell_text(after, op)
            if key == "A" and idx == 4 and got == op["value"] + "\n":
                got = got[:-1]  # the optional picture sits in one extra (text-less) last paragraph
            if got != op["value"]:
                problems.append(f"set_cell {op['label']}: got {got[:60]!r}")
            targets.add(key_for(op))
            checked += 1
        elif kind == "replace_in_cell":
            got = cell_text(after, op)
            was = cell_text(before, op)
            expect = was.replace(op["find"], op["replace"], 1)
            if got != expect:
                problems.append(f"replace_in_cell {op['label']}: got {got[:80]!r} expected {expect[:80]!r}")
            targets.add(key_for(op))
            checked += 1
        elif kind == "replace_all":
            n_new = after.text.plain().count(op["replace"])
            n_old_left = after.text.plain().count(op["find"]) if op["find"] not in op["replace"] else None
            if n_new < op["expect_count"] or n_old_left:
                problems.append(f"replace_all: new={n_new} old_left={n_old_left}")
            checked += 1
        elif kind == "insert_row":
            checked += 1
    # untouched cells: compare every other cell (D1 has shifted rows after the insert: compare up to row 6 only)
    cb, ca = all_cells(before), all_cells(after)
    changed_elsewhere = []
    for k, v in cb.items():
        if k in targets:
            continue
        if key == "D1":
            row = k[-1][0]
            if row >= 7:
                continue
        if key in ("D2", "E"):
            # replace_all targets: allow cells whose text differs only by the replace_all change
            ops_all = [o for o in task["ops"] if o["op"] == "replace_all"]
            v2 = v
            for o in ops_all:
                v2 = v2.replace(o["find"], o["replace"])
            if ca.get(k) in (v, v2):
                continue
        if ca.get(k) != v:
            changed_elsewhere.append((k, v[:40], (ca.get(k) or "")[:40]))
    if key == "D1":
        t = after.tables.all[0]
        if t.row_count != 9 or t.cell(8, 0).text != "계" or t.cell_map[7][0].anchor != (1, 0):
            problems.append(f"D1 structure: rows={t.row_count} r8c0={t.cell(8, 0).text!r} r7c0 anchor={t.cell_map[7][0].anchor}")
        if t.cell(8, 1).text != "N건" or t.cell(8, 5).text != "〔비공개 값〕" or t.cell(7, 1).text != "7":
            problems.append("D1 '계' row / new row values wrong")
    if key == "A":
        pics = after.media.pictures
        if not pics:
            problems.append("A: no picture found")
    if key == "C":
        plain = after.text.plain()
        problems += [] if plain.count("〔비공개 값〕") == 1 and plain.count("□ 업체명:") == 5 else [f"C 업체명 counts {plain.count('□ 업체명:')}"]
        problems += [] if plain.count("■ 동의") == 1 and plain.count("□ 동의") == before.text.plain().count("□ 동의") - 1 else ["C 동의 counts"]
    summary[key] = {"checked_ops": checked, "problems": problems, "other_cells_changed": changed_elsewhere[:10],
                    "other_cells_changed_count": len(changed_elsewhere), "cells_compared": len(cb)}
    print(key, json.dumps(summary[key], ensure_ascii=False)[:1500])

(TOOL / "work" / "verify.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
