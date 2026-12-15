"""Verifies one tool output against the task spec, through Hangul 2024.

Usage: python harness/verify.py <tool> <doc> [<output file>] [--base-only]
  doc: A | B | C | D1 | D2 | E

Steps (all through our own hidden Hwp.exe):
  1. open with dialogs enabled -> record warning/recovery dialogs, page count
  2. re-save as HWPX (Hangul's own view of the file) and render page images
  3. same for the task input once (renders/base/<doc>/)
  4. per-page pixel diff, per-operation text check on the table grid,
     unexpected text changes elsewhere, char/paragraph format of filled cells
Result: outputs/<tool>/verify/<doc>.json, images in renders/<tool>/<doc>/
"""
from __future__ import annotations

import copy
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import hwpxgrid  # noqa: E402
from hwpsess import Session, dump_json  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DPI = 110
TOL = 24
NOISE = 0.00002
SPEC = json.loads((ROOT / "tasks" / "tasks.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------- Hangul pass
def hangul_pass(src: Path, out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("p*.png"):
        old.unlink()
    sess = Session()
    info: dict = {}
    try:
        info = sess.open_checked(src, out_dir / "dialogs")
        if not info.get("opened"):
            return info
        info["text_chars"] = len(sess.text())
        sess.save_as(out_dir / "as_hangul.hwpx", "HWPX")
        raw = sess.hwp.hwp
        # A document whose first character is a table opens with that object
        # selected, and CreatePageImage then draws only the selected object.
        sess.hwp.HAction.Run("Cancel")
        sess.hwp.MovePos(2)
        t0 = time.time()
        for i in range(info.get("pages", 0)):
            bmp = out_dir / f"p{i + 1:03d}.bmp"
            sess.guarded(lambda: raw.CreatePageImage(str(bmp), i, DPI, 24, "bmp"), 60)
            Image.open(bmp).convert("RGB").save(out_dir / f"p{i + 1:03d}.png", optimize=False)
            bmp.unlink()
        info["render_s"] = round(time.time() - t0, 2)
    except Exception as exc:
        info["error"] = repr(exc)
    finally:
        sess.close_doc()
        sess.quit()
    return info


# ---------------------------------------------------------------- pixel diff
def pixel_diff(base_dir: Path, out_dir: Path, prefix: str = "diff") -> dict:
    a = sorted(base_dir.glob("p[0-9]*.png"))
    b = sorted(out_dir.glob("p[0-9]*.png"))
    res = {"pages_base": len(a), "pages_out": len(b), "changed": [], "max_ratio": 0.0}
    for old in out_dir.glob(f"{prefix}_p*.png"):
        old.unlink()
    for pa, pb in zip(a, b):
        ia = np.asarray(Image.open(pa).convert("RGB")).astype(np.int16)
        ib = np.asarray(Image.open(pb).convert("RGB")).astype(np.int16)
        if ia.shape != ib.shape:
            res["changed"].append({"page": int(pa.stem[1:]), "size_mismatch": True})
            continue
        mask = (np.abs(ia - ib) > TOL).any(axis=2)
        ratio = float(mask.mean())
        if ratio > NOISE:
            ys, xs = np.where(mask)
            res["changed"].append({"page": int(pa.stem[1:]), "ratio": round(ratio, 5),
                                   "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]})
            red = ib.astype(np.uint8).copy()
            red[mask] = [255, 0, 0]
            side = np.concatenate([ia.astype(np.uint8), ib.astype(np.uint8), red], axis=1)
            Image.fromarray(side).save(out_dir / f"{prefix}_{pa.stem}.png")
        res["max_ratio"] = max(res["max_ratio"], round(ratio, 5))
    res["changed_pages"] = [c["page"] for c in res["changed"]]
    return res


# ---------------------------------------------------------------- text checks
def norm(s: str) -> str:
    return " ".join(s.split())


def judge(actual: str, expected: str) -> str:
    if actual == expected:
        return "exact"
    if norm(actual) == norm(expected):
        return "whitespace"
    return "wrong"


def flatten(doc: hwpxgrid.Doc) -> dict[str, str]:
    """Every cell text keyed by its address path, plus body paragraphs."""
    out: dict[str, str] = {}

    def walk(table: hwpxgrid.Table, prefix: str) -> None:
        for (r, c), cell in sorted(table.cells.items()):
            key = f"{prefix}/r{r}c{c}"
            out[key] = cell.text
            for i, nt in enumerate(cell.nested):
                walk(nt, f"{key}/n{i}")

    for ti, table in enumerate(doc.tables):
        walk(table, f"t{ti}")
    for i, text in enumerate(doc.body):
        out[f"body{i}"] = text
    return out


def op_key(op: dict) -> str:
    key = f"t{op['table']}"
    for step in op.get("nested", []):
        key += f"/r{step['row']}c{step['col']}/n{step['index']}"
    return f"{key}/r{op['row']}c{op['col']}"


def check_ops(doc_id: str, base: hwpxgrid.Doc, out: hwpxgrid.Doc) -> dict:
    spec = SPEC[doc_id]
    exp = flatten(base)
    act = flatten(out)
    results: list[dict] = []
    targeted: set[str] = set()
    row_inserted = False

    ops = copy.deepcopy(spec["ops"])
    if doc_id == "D1":
        base_rows, out_rows = base.tables[0].rows, out.tables[0].rows
        row_inserted = out_rows == base_rows + 1
        if row_inserted:
            # Shift the expected grid: rows below the insert point move down by one.
            shifted: dict[str, str] = {}
            for key, val in exp.items():
                if key.startswith("t0/r"):
                    r = int(key[4:key.index("c")])
                    c = key[key.index("c"):]
                    if r >= 7:
                        key = f"t0/r{r + 1}{c}"
                shifted[key] = val
            for c in range(1, 8):
                shifted[f"t0/r7c{c}"] = ""
            exp = shifted
            for op in ops[:8]:
                if op["row"] >= 7:
                    op["row"] += 1
        else:
            ops = ops[:9]  # the fill of the new row is impossible without the row

    for op in ops:
        kind = op["op"]
        if kind == "set_cell":
            key = op_key(op)
            targeted.add(key)
            exp[key] = op["value"]
            results.append({"op": kind, "key": key, "label": op["label"],
                            "result": judge(act.get(key, "<missing>"), op["value"]),
                            "actual": act.get(key, "<missing>")[:120]})
        elif kind == "replace_in_cell":
            key = op_key(op)
            targeted.add(key)
            before = exp.get(key, "")
            want = before.replace(op["find"], op["replace"], 1)
            exp[key] = want
            results.append({"op": kind, "key": key, "label": op["label"],
                            "result": judge(act.get(key, "<missing>"), want),
                            "actual": act.get(key, "<missing>")[:120]})
        elif kind == "replace_all":
            hits = [k for k, v in exp.items() if op["find"] in v]
            ok = 0
            for k in hits:
                targeted.add(k)
                exp[k] = exp[k].replace(op["find"], op["replace"])
                ok += judge(act.get(k, "<missing>"), exp[k]) != "wrong"
            results.append({"op": kind, "find": op["find"][:30], "expected_hits": len(hits), "replaced": ok,
                            "result": "exact" if ok == len(hits) and hits else "wrong"})
        elif kind == "insert_row":
            span_base = base.tables[0].cells[(1, 0)].row_span
            span_out = out.tables[0].cells[(1, 0)].row_span if (1, 0) in out.tables[0].cells else None
            results.append({"op": kind, "result": "exact" if row_inserted else "wrong",
                            "rows_base": base.tables[0].rows, "rows_out": out.tables[0].rows,
                            "merged_into_span": span_out == span_base + 1})
        elif kind == "read_all_text":
            results.append({"op": kind, "result": "n/a"})

    unexpected = []
    for key in sorted(set(exp) | set(act)):
        if key in targeted:
            continue
        if exp.get(key) != act.get(key):
            unexpected.append({"key": key, "expected": (exp.get(key) or "<none>")[:80],
                               "actual": (act.get(key) or "<none>")[:80]})
    graded = [r for r in results if r["result"] != "n/a"]
    return {
        "ops_total": len(spec["ops"]) - sum(o["op"] == "read_all_text" for o in spec["ops"]),
        "ops_ok": sum(r["result"] in ("exact", "whitespace") for r in graded),
        "ops_exact": sum(r["result"] == "exact" for r in graded),
        "results": results,
        "failed": [r for r in graded if r["result"] == "wrong"],
        "whitespace_only": [r for r in graded if r["result"] == "whitespace"],
        "unexpected_changes": len(unexpected),
        "unexpected_examples": unexpected[:12],
        "pics_base": base.pics_total, "pics_out": out.pics_total,
        "targeted": sorted(targeted),
    }


def check_format(base: hwpxgrid.Doc, out: hwpxgrid.Doc, targeted: list[str]) -> dict:
    """Compares char shape / alignment of filled cells with the blank cell's own shape."""
    def find_cell(doc: hwpxgrid.Doc, key: str):
        parts = key.split("/")
        if not parts[0].startswith("t"):
            return None
        try:
            table = doc.tables[int(parts[0][1:])]
            cell = None
            for part in parts[1:]:
                if part.startswith("r"):
                    r, c = part[1:].split("c")
                    cell = table.cells[(int(r), int(c))]
                else:
                    table = cell.nested[int(part[1:])]
            return cell
        except (KeyError, IndexError, AttributeError):
            return None

    diffs = []
    same = 0
    for key in targeted:
        cb, co = find_cell(base, key), find_cell(out, key)
        if cb is None or co is None:
            continue
        ref = hwpxgrid.cell_format(base, cb, only_text_runs=False)
        got = hwpxgrid.cell_format(out, co, only_text_runs=True)
        if not got:
            continue
        if all(g in ref for g in got):
            same += 1
        else:
            diffs.append({"key": key, "blank_cell": ref[:3], "filled": got[:3]})
    return {"cells_same_format": same, "cells_format_changed": len(diffs), "examples": diffs[:8]}


# ---------------------------------------------------------------- main
def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    tool, doc_id = args[0], args[1]
    spec = SPEC[doc_id]
    base_dir = ROOT / "renders" / "base" / doc_id
    if not (base_dir / "as_hangul.hwpx").exists():
        info = hangul_pass(ROOT / spec["input"], base_dir)
        dump_json(info, base_dir / "hangul.json")
        print("base", doc_id, {k: info.get(k) for k in ("opened", "pages", "dialogs", "error")}, flush=True)
    if "--base-only" in sys.argv:
        return
    base_info = json.loads((base_dir / "hangul.json").read_text(encoding="utf-8"))

    out_file = Path(args[2]) if len(args) > 2 else ROOT / "outputs" / tool / spec["output"]
    primary = len(args) <= 2 or out_file.stem == doc_id  # same task, possibly another extension
    name = doc_id if primary else out_file.stem
    res: dict = {"tool": tool, "doc": doc_id, "file": str(out_file), "exists": out_file.exists(),
                 "format_changed": out_file.suffix != Path(spec["output"]).suffix}
    if out_file.exists():
        res["bytes"] = out_file.stat().st_size
        out_dir = ROOT / "renders" / tool / name
        info = hangul_pass(out_file, out_dir)
        res["hangul"] = info
        res["pages_base"] = base_info.get("pages")
        if info.get("opened") and (out_dir / "as_hangul.hwpx").exists():
            res["pixels"] = pixel_diff(base_dir, out_dir)
            ref_dir = ROOT / "renders" / "pyhwpx" / doc_id
            if tool != "pyhwpx" and (ref_dir / "p001.png").exists():
                # Same edit typed in Hangul itself: how close is this tool's result?
                ref = pixel_diff(ref_dir, out_dir, "vsref")
                res["vs_hangul_typed"] = {k: ref[k] for k in ("pages_base", "pages_out", "changed_pages", "max_ratio")}
            base_doc = hwpxgrid.load(str(base_dir / "as_hangul.hwpx"))
            out_doc = hwpxgrid.load(str(out_dir / "as_hangul.hwpx"))
            res["tables_base"], res["tables_out"] = len(base_doc.tables), len(out_doc.tables)
            try:
                res["ops"] = check_ops(doc_id, base_doc, out_doc)
                res["format"] = check_format(base_doc, out_doc, res["ops"].pop("targeted"))
            except Exception as exc:
                res["ops_error"] = repr(exc)
    dump_json(res, ROOT / "outputs" / tool / "verify" / f"{name}.json")
    brief = {"exists": res["exists"]}
    if "hangul" in res:
        h = res["hangul"]
        brief.update(opened=h.get("opened"), dialogs=len(h.get("dialogs", [])), pages=f"{h.get('pages')}/{res['pages_base']}")
    if "ops" in res:
        o = res["ops"]
        brief.update(ops=f"{o['ops_ok']}/{o['ops_total']}", unexpected=o["unexpected_changes"],
                     fmt_changed=res["format"]["cells_format_changed"],
                     changed_pages=res["pixels"]["changed_pages"][:12])
        if "vs_hangul_typed" in res:
            brief["differs_from_hangul_typed"] = res["vs_hangul_typed"]["changed_pages"][:12]
    if "ops_error" in res:
        brief["ops_error"] = res["ops_error"]
    print(tool, name, brief, flush=True)


if __name__ == "__main__":
    main()
