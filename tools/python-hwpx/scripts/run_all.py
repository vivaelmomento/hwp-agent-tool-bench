"""Run the tasks/tasks.json operations with python-hwpx's public API only.

Usage: .venv/Scripts/python -I scripts/run_all.py [A B C D1 D2 E]

- .hwp inputs are opened with python-hwpx's own HWP 5.0 reader (HwpxDocument.open) and saved as .hwpx,
  as the hwpx-plugin skill instructs (.hwp is input-only; HWP 5.0 writing is experimental in the library).
  An experimental .hwp copy is also written to tools/python-hwpx/work/experimental_hwp/ for reference.
- .hwpx input (C) is saved with mode="patch", fallback="error" first (byte-preserving), as the skill says.
- No raw XML/ZIP editing, no regex substitution: an operation the API cannot do is recorded as failed.
"""

from __future__ import annotations

import json
import shutil
import sys
import time
import traceback
import warnings
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
TOOL = Path(__file__).resolve().parents[1]
ROOT = TOOL.parents[1]
OUT = ROOT / "outputs" / "python-hwpx"
WORK = TOOL / "work"
EXP = WORK / "experimental_hwp"

import hwpx  # noqa: E402
from hwpx import HwpxDocument, PreservationDowngradeError  # noqa: E402

TASKS = json.loads((ROOT / "tasks" / "tasks.json").read_text(encoding="utf-8"))


# ----------------------------------------------------------------------------- addressing
def resolve_table(doc, table_index, nested):
    table = doc.tables.all[table_index]
    for hop in nested or []:
        table = table.cell(hop["row"], hop["col"]).tables[hop["index"]]
    return table


def resolve_cell(doc, op):
    return resolve_table(doc, op["table"], op.get("nested")).cell(op["row"], op["col"])


# ----------------------------------------------------------------------------- operations
def op_set_cell(doc, op):
    cell = resolve_cell(doc, op)
    value = op["value"]
    if "\n" in value:
        cell.set_text(value, split_paragraphs=True)  # each line its own paragraph
    else:
        cell.set_text(value)
    return f"set ({op['row']},{op['col']}) -> {len(cell.paragraphs)} paragraph(s)"


def op_replace_in_cell(doc, op):
    cell = resolve_cell(doc, op)
    find, repl = op["find"], op["replace"]
    hits = []
    for p in cell.paragraphs:  # the cell's own paragraphs (nested tables are not among them)
        start = p.text.find(find)
        while start != -1:
            hits.append((p, start))
            start = p.text.find(find, start + 1)
    if not hits:
        raise LookupError(f"{find!r} not found in cell paragraphs {[p.text for p in cell.paragraphs]!r}")
    if len(hits) > 1:
        raise LookupError(f"{find!r} occurs {len(hits)} times in the cell; ambiguous")
    paragraph, start = hits[0]
    paragraph.replace_range(start, start + len(find), repl)  # public API: keeps runs, char shape by position
    return f"replace_range in paragraph -> {paragraph.text!r}"


def op_replace_all(doc, op):
    n = doc.text.replace(op["find"], op["replace"], everywhere=True)
    status = "ok" if n == op.get("expect_count", n) else "count-mismatch"
    if n != op.get("expect_count", n):
        raise AssertionError(f"replaced {n}, expected {op['expect_count']}")
    return f"replaced {n} (expect {op.get('expect_count')}) {status}"


def op_insert_row(doc, op):
    table = resolve_table(doc, op["table"], op.get("nested"))
    before = table.row_count
    side = op.get("_side", "below")
    # "below" = the literal op. "above" on the same row puts the new row inside the vertical merge that ends
    # at that row (insert_rows grows a merged cell only across new rows it already spans); rows 3-6 are empty
    # clones, so the content result is the same as "below 6".
    ref = op["below_row"]
    doc.tables.insert_rows(table, ref, 1, side=side)
    # Is the new row covered by the left vertical merge?
    new_row = op["below_row"] + 1 if side == "below" else op["below_row"]
    grid = table.cell_map
    pos = grid[new_row][0]
    merged = pos.anchor[0] != new_row
    return f"rows {before}->{table.row_count}, side={side}, new row {new_row} col0 anchor={pos.anchor} span={pos.span} in_merge={merged}"


def op_insert_image(doc, op, task):
    t = task["ops"][4]  # A: '사용결과' cell = table 1 (5,1)
    cell = resolve_cell(doc, t)
    data = (ROOT / op["file"]).read_bytes()
    item = doc.media.add_image(data, "png")
    paragraph = cell.add_paragraph("")
    width_mm, height_mm = 50.0, 50.0 * 400 / 640
    hwpunit = 7200 / 25.4
    pic = paragraph.add_picture(item, width=int(width_mm * hwpunit), height=int(height_mm * hwpunit))
    return f"picture {pic.__class__.__name__} item={item} in new last paragraph of the cell"


def op_read_all_text(doc, op, src):
    t0 = time.perf_counter()
    d2 = HwpxDocument.open(src)
    text = d2.text.plain()
    t1 = time.perf_counter()
    (WORK / "E_text.txt").write_text(text, encoding="utf-8")
    return {"seconds": round(t1 - t0, 3), "chars": len(text), "chars_no_ws": len("".join(text.split()))}


# ----------------------------------------------------------------------------- driver
def save(doc, target: Path, is_hwpx_input: bool):
    info = {}
    if is_hwpx_input:
        try:
            rep = doc.save(target, format="hwpx", mode="patch", fallback="error")
            info["save_mode_requested"] = "patch"
        except PreservationDowngradeError as exc:
            info["patch_refused"] = str(exc)[:300]
            rep = doc.save(target, format="hwpx")
            info["save_mode_requested"] = "auto"
    else:
        rep = doc.save(target, format="hwpx")
        info["save_mode_requested"] = "auto"
    info["actual_mode"] = getattr(rep, "actual_mode", None)
    info["report_ok"] = getattr(rep, "ok", None)
    try:
        info["report"] = json.loads(json.dumps(rep.to_dict(), default=str))  # type: ignore[attr-defined]
    except Exception:
        info["report"] = repr(rep)[:2000]
    return info


def run_doc(key: str):
    task = TASKS[key]
    src = ROOT / task["input"]
    is_hwpx = src.suffix.lower() == ".hwpx"
    out_name = Path(task["output"]).with_suffix(".hwpx").name
    target = OUT / out_name
    result = {"input": task["input"], "output": str(target.relative_to(ROOT)).replace("\\", "/"), "ops": [],
              "insert_side": INSERT_SIDE, "fix_overflow": FIX_OVERFLOW}
    caught_all = []
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        t0 = time.perf_counter()
        doc = HwpxDocument.open(src)
        t_open = time.perf_counter() - t0
        rep = doc.conversion_report
        if rep is not None:
            result["conversion_report"] = {"unconverted": dict(rep.unconverted), "dropped": dict(rep.dropped)}
        ops = list(task["ops"])
        for i, op in enumerate(ops):
            entry = {"i": i, "op": op["op"], "label": op.get("label", "")}
            ts = time.perf_counter()
            try:
                if op["op"] == "set_cell":
                    entry["detail"] = op_set_cell(doc, op)
                elif op["op"] == "replace_in_cell":
                    entry["detail"] = op_replace_in_cell(doc, op)
                elif op["op"] == "replace_all":
                    entry["detail"] = op_replace_all(doc, op)
                elif op["op"] == "insert_row":
                    entry["detail"] = op_insert_row(doc, dict(op, _side=INSERT_SIDE))
                elif op["op"] == "read_all_text":
                    entry["detail"] = op_read_all_text(doc, op, src)
                else:
                    raise NotImplementedError(op["op"])
                entry["ok"] = True
            except Exception as exc:
                entry["ok"] = False
                entry["why"] = f"{type(exc).__name__}: {exc}"[:600]
                entry["trace"] = traceback.format_exc(limit=3)[-800:]
            entry["seconds"] = round(time.perf_counter() - ts, 3)
            result["ops"].append(entry)
        for j, op in enumerate(task.get("optional", [])):
            entry = {"i": f"optional{j}", "op": op["op"], "label": op.get("where", "")}
            try:
                entry["detail"] = op_insert_image(doc, op, task)
                entry["ok"] = True
            except Exception as exc:
                entry["ok"] = False
                entry["why"] = f"{type(exc).__name__}: {exc}"[:600]
            result["ops"].append(entry)
        ts = time.perf_counter()
        # Library guidance (known-traps, save warning table-taller-than-page): after filling cells call
        # fix_page_overflow() so Hancom lets a table taller than the page run across pages instead of cutting it.
        if FIX_OVERFLOW:
            fixed = doc.tables.fix_page_overflow()
            result["fix_page_overflow"] = [doc.tables.all.index(t) if t in doc.tables.all else "?" for t in fixed]
        try:
            result["save"] = save(doc, target, is_hwpx)
        except Exception as exc:
            result["save"] = {"error": f"{type(exc).__name__}: {exc}"[:800]}
        t_save = time.perf_counter() - ts
        result["seconds"] = round(time.perf_counter() - t0, 3)
        result["seconds_open"] = round(t_open, 3)
        result["seconds_save"] = round(t_save, 3)
        caught_all = [f"{w.category.__name__}: {w.message}"[:400] for w in caught]
    result["warnings"] = caught_all
    # Experimental HWP 5.0 copy (library's experimental writer), not the deliverable.
    if not is_hwpx and target.exists() and not OUT_OVERRIDE:
        EXP.mkdir(parents=True, exist_ok=True)
        exp_target = EXP / Path(task["output"]).name
        if exp_target.exists():
            exp_target.unlink()
        with warnings.catch_warnings(record=True) as caught2:
            warnings.simplefilter("always")
            try:
                d3 = HwpxDocument.open(target)
                ts = time.perf_counter()
                r3 = d3.save(exp_target, format="hwp")
                result["experimental_hwp"] = {
                    "path": str(exp_target.relative_to(ROOT)).replace("\\", "/"),
                    "seconds": round(time.perf_counter() - ts, 3),
                    "ok": getattr(r3, "ok", None),
                }
            except Exception as exc:
                result["experimental_hwp"] = {"error": f"{type(exc).__name__}: {exc}"[:600]}
            result.setdefault("experimental_hwp", {})["warnings"] = [str(w.message)[:300] for w in caught2]
    return result


import os  # noqa: E402

INSERT_SIDE = os.environ.get("BENCH_INSERT_SIDE", "above")
FIX_OVERFLOW = os.environ.get("BENCH_FIX_OVERFLOW", "1") == "1"
OUT_OVERRIDE = os.environ.get("BENCH_OUT_DIR")
if OUT_OVERRIDE:
    OUT = Path(OUT_OVERRIDE)

if __name__ == "__main__":
    keys = sys.argv[1:] or ["A", "B", "C", "D1", "D2", "E"]
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    results_path = WORK / os.environ.get("BENCH_RESULTS", "results.json")
    results = json.loads(results_path.read_text(encoding="utf-8")) if results_path.exists() else {}
    results["_engine"] = {"python-hwpx": hwpx.__version__, "python": sys.version.split()[0]}
    for key in keys:
        print(f"== {key}")
        r = run_doc(key)
        results[key] = r
        for e in r["ops"]:
            flag = "OK " if e["ok"] else "ERR"
            print(f"  {flag} [{e['i']}] {e['op']} {e.get('label','')[:30]} :: {str(e.get('detail') or e.get('why'))[:200]}")
        print("  save:", {k: v for k, v in r.get("save", {}).items() if k != "report"})
        print("  seconds:", r["seconds"], "warnings:", len(r["warnings"]))
        for w in r["warnings"][:8]:
            print("   W", w[:300])
        if "experimental_hwp" in r:
            print("  experimental hwp:", r["experimental_hwp"])
    results_path.write_text(json.dumps(results, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
