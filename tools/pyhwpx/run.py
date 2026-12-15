"""Baseline: performs the bench tasks with Hangul automation (pyhwpx) only.

Usage: python tools/pyhwpx/run.py [A B C D1 D2 E]
Navigation is what a pyhwpx-only agent would do: enter the n-th table, walk
cells with TableRightCell (row-major order), and use forward find inside the
table for nested tables and partial replacements.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "harness"))
import hwpxgrid  # noqa: E402
from hwpsess import MSGBOX_AUTO, Session, dump_json  # noqa: E402

SPEC = json.loads((ROOT / "tasks" / "tasks.json").read_text(encoding="utf-8"))
OUT = ROOT / "outputs" / "pyhwpx"


class Editor:
    def __init__(self, sess: Session, base: hwpxgrid.Doc):
        self.s = sess
        self.hwp = sess.hwp
        self.base = base
        self.log: list[dict] = []

    def run(self, name: str) -> bool:
        return bool(self.hwp.HAction.Run(name))

    # -- navigation ---------------------------------------------------------
    def hangul_table_index(self, index: int) -> int:
        """get_into_nth_table counts nested tables too (document order), so a
        top-level index must be shifted by the nested tables that come before."""
        def count(table: hwpxgrid.Table) -> int:
            return sum(1 + count(n) for c in table.cells.values() for n in c.nested)
        return index + sum(count(t) for t in self.base.tables[:index])

    def enter_table(self, index: int) -> None:
        if not self.hwp.get_into_nth_table(self.hangul_table_index(index)):
            raise RuntimeError(f"cannot enter table {index}")
        self.run("Cancel")

    def walk_steps(self, table: int, row: int, col: int) -> int:
        """TableRightCell walks geometrically: in every row it visits each cell
        that covers the row, so a row-spanning cell is visited once per row."""
        t = self.base.tables[table]
        cover: dict[tuple[int, int], tuple[int, int]] = {}
        for (r, c), cell in t.cells.items():
            for rr in range(r, r + cell.row_span):
                for cc in range(c, c + cell.col_span):
                    cover[(rr, cc)] = (r, c)
        steps = 0
        for r in range(t.rows):
            seen: list[tuple[int, int]] = []
            for c in range(t.cols):
                key = cover.get((r, c))
                if key is None or key in seen:
                    continue
                seen.append(key)
                if key == (row, col):
                    return steps
                steps += 1
        raise KeyError((table, row, col))

    def goto_cell(self, table: int, row: int, col: int) -> None:
        steps = self.walk_steps(table, row, col)
        self.enter_table(table)
        for _ in range(steps):
            if not self.run("TableRightCell"):
                raise RuntimeError(f"TableRightCell failed in table {table}")

    def find(self, text: str) -> None:
        if not self.hwp.find(text, direction="Forward", SeveralWords=0):
            raise RuntimeError(f"not found: {text!r}")

    # -- editing ------------------------------------------------------------
    def type_text(self, value: str) -> None:
        for i, part in enumerate(value.split("\n")):
            if i:
                self.run("BreakPara")
            if part:
                self.hwp.insert_text(part)

    def set_current_cell(self, value: str) -> None:
        self.run("MoveListBegin")
        self.run("MoveSelListEnd")
        self.run("Delete")
        self.type_text(value)

    def replace_here(self, find: str, replace: str) -> None:
        """Replaces the first match at or after the caret (selection is typed over)."""
        self.find(find)
        self.hwp.insert_text(replace)

    def attempt(self, label: str, fn) -> None:
        try:
            fn()
            self.log.append({"op": label, "ok": True})
        except Exception as exc:
            self.log.append({"op": label, "ok": False, "why": repr(exc)})


def simple_ops(ed: Editor, ops: list[dict]) -> None:
    """Top-level (non-nested) set_cell / replace_in_cell / replace_all."""
    for op in ops:
        kind = op["op"]
        if op.get("nested"):
            continue
        if kind == "set_cell":
            def do(op=op):
                ed.goto_cell(op["table"], op["row"], op["col"])
                ed.set_current_cell(op["value"])
            ed.attempt(op["label"], do)
        elif kind == "replace_in_cell":
            def do(op=op):
                ed.goto_cell(op["table"], op["row"], op["col"])
                ed.run("MoveListBegin")
                ed.replace_here(op["find"], op["replace"])
            ed.attempt(op["label"], do)
        elif kind == "replace_all":
            def do(op=op):
                if not ed.hwp.find_replace_all(op["find"], op["replace"], SeveralWords=0):
                    raise RuntimeError("find_replace_all returned False")
            ed.attempt("replace_all " + op["find"][:20], do)


def do_a(ed: Editor) -> None:
    simple_ops(ed, SPEC["A"]["ops"])


def do_a_plus(ed: Editor) -> None:
    """What the human-made answer did on top of filling: let the table break
    across pages and justify the long cells (separate output A_plus.hwp).
    A plain fill leaves the table clipped at the bottom of page 2."""
    simple_ops(ed, SPEC["A"]["ops"])

    def page_break():
        ed.enter_table(1)
        pset = ed.hwp.HParameterSet.HShapeObject
        ed.hwp.HAction.GetDefault("TablePropertyDialog", pset.HSet)
        # The form's table is "treat as character", which can never break
        # across pages; its page-break setting (by cell) only works once that is off.
        pset.TreatAsChar = 0
        if not ed.hwp.HAction.Execute("TablePropertyDialog", pset.HSet):
            raise RuntimeError("TablePropertyDialog failed")
    ed.attempt("table: treat-as-character off", page_break)

    def justify():
        for row in (2, 3):
            ed.goto_cell(1, row, 1)
            ed.run("MoveListBegin")
            ed.run("MoveSelListEnd")
            if not ed.run("ParagraphShapeAlignJustify"):
                raise RuntimeError("align failed")
            ed.run("Cancel")
    ed.attempt("justify long cells", justify)


def do_a_img(ed: Editor) -> None:
    """Optional capability: picture at the end of the big cell (separate output)."""
    simple_ops(ed, SPEC["A"]["ops"])

    def image():
        ed.goto_cell(1, 5, 1)
        ed.run("MoveListEnd")
        ed.run("BreakPara")
        ctrl = ed.hwp.insert_picture(str(ROOT / "tasks" / "sample_photo.png"), treat_as_char=True,
                                     sizeoption=1, width=60, height=38)
        if not ctrl:
            raise RuntimeError("insert_picture returned nothing")
    ed.attempt("optional insert_image", image)


def do_b(ed: Editor) -> None:
    # Every target cell lives in the nested 13x9 table: reach each one from its
    # label with forward find, then step right (or down for the figures row).
    right = ["업체명", "대 표 자", "영업소재지", "전화번호", "사업자번호", "법인등록번호",
             "증명서 용도", "제 출 처", "사 업 명", "사업개요"]
    down = ["계약번호", "계약일자", "계약기간", "계약금액", "완료일자", "지분율(%)", "실적(원)"]
    ops = [o for o in SPEC["B"]["ops"] if o["op"] == "set_cell"]
    for label, op in zip(right + down, ops):
        def do(label=label, op=op):
            ed.enter_table(0)
            ed.find(label)
            ed.run("Cancel")
            if not ed.run("TableRightCell" if label in right else "TableLowerCell"):
                raise RuntimeError("cell move failed")
            ed.set_current_cell(op["value"])
        ed.attempt(op["label"], do)
    mark = SPEC["B"]["ops"][-1]

    def do_mark():
        ed.enter_table(0)
        ed.replace_here(mark["find"], mark["replace"])
    ed.attempt(mark["label"], do_mark)


def do_c(ed: Editor) -> None:
    ops = SPEC["C"]["ops"]
    simple_ops(ed, ops)
    nested = [o for o in ops if o.get("nested")]

    # Table 102 nested table 0, first data row: from the header's last cell,
    # TableRightCell wraps to the first cell of the next row.
    row = [o for o in nested if o["table"] == 102]

    def fill_summary():
        ed.enter_table(102)
        ed.find("용역이행 또는 납품완료일자")
        ed.run("Cancel")
        ed.run("TableRightCell")  # header '비고'
        for op in sorted(row, key=lambda o: o["col"]):
            if not ed.run("TableRightCell"):
                raise RuntimeError("cell move failed")
            ed.set_current_cell(op["value"])
    ed.attempt("총괄표 첫 데이터 행 5칸(중첩 표)", fill_summary)

    org = next(o for o in nested if o["table"] == 104)

    def fill_org():
        ed.enter_table(104)
        ed.find("사업관리자(PM)")
        ed.run("Cancel")
        if not ed.run("TableLowerCell"):
            raise RuntimeError("cell move failed")
        ed.set_current_cell(org["value"])
    ed.attempt(org["label"], fill_org)


def do_d1(ed: Editor) -> None:
    ops = SPEC["D1"]["ops"]
    simple_ops(ed, ops[:8])

    def insert_row():
        ed.goto_cell(0, 6, 1)
        if not ed.run("TableInsertLowerRow"):
            raise RuntimeError("TableInsertLowerRow failed")
    ed.attempt("insert_row", insert_row)

    def merge_into_span():
        # Hangul gives the new row its own first-column cell; a user merges it
        # into the vertical group by hand, so do the same.
        ed.goto_cell(0, 1, 0)
        ed.run("TableCellBlock")
        ed.run("TableCellBlockExtend")
        if not ed.run("TableLowerCell"):
            raise RuntimeError("cell move failed")
        if not ed.run("TableMergeCell"):
            raise RuntimeError("TableMergeCell failed")
        ed.run("Cancel")
    ed.attempt("merge new row into the vertical span", merge_into_span)

    def fill_new():
        ed.goto_cell(0, 6, 1)
        if not ed.run("TableLowerCell"):
            raise RuntimeError("cell move failed")
        ed.set_current_cell(ops[9]["value"])
    ed.attempt(ops[9]["label"], fill_new)


def do_d2(ed: Editor) -> None:
    simple_ops(ed, SPEC["D2"]["ops"])


def do_e(ed: Editor) -> None:
    t0 = time.time()
    text = ed.s.text()
    ed.log.append({"op": "read_all_text", "ok": True, "seconds": round(time.time() - t0, 2), "chars": len(text)})
    simple_ops(ed, SPEC["E"]["ops"])


RUNNERS = {"A": do_a, "A_img": do_a_img, "A_plus": do_a_plus, "B": do_b, "C": do_c, "D1": do_d1, "D2": do_d2, "E": do_e}


def main() -> None:
    docs = sys.argv[1:] or list(RUNNERS)
    OUT.mkdir(parents=True, exist_ok=True)
    report_path = OUT / "run_log.json"
    report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else {}
    for doc in docs:
        key = doc.split("_")[0]
        spec = SPEC[key]
        base = hwpxgrid.load(str(ROOT / "renders" / "base" / key / "as_hangul.hwpx"))
        out = OUT / (spec["output"] if doc == key else f"{doc}{Path(spec['output']).suffix}")
        sess = Session()
        entry: dict = {}
        ed = None
        try:
            t_open = time.time()
            info = sess.open_checked(ROOT / spec["input"])
            sess.hwp.SetMessageBoxMode(MSGBOX_AUTO)
            entry["open_s"] = round(time.time() - t_open, 2)
            ed = Editor(sess, base)
            t0 = time.time()
            sess.guarded(lambda: RUNNERS[doc](ed), 600)
            entry["edit_s"] = round(time.time() - t0, 2)
            t1 = time.time()
            sess.save_as(out, "HWPX" if out.suffix == ".hwpx" else "HWP")
            entry["save_s"] = round(time.time() - t1, 2)
            entry["ops"] = ed.log
            entry["failed"] = [x for x in ed.log if not x["ok"]]
            entry["pages_before"] = info.get("pages")
        except Exception as exc:
            entry["error"] = repr(exc)
        finally:
            if ed is not None:
                ed.hwp = None  # the pyhwpx object must die with its session (see hwpsess.quit)
            sess.close_doc()
            sess.quit()
        report[doc] = entry
        print(doc, {k: v for k, v in entry.items() if k != "ops"}, flush=True)
        dump_json(report, report_path)


if __name__ == "__main__":
    main()
