"""Neutral structural reader for HWPX files that Hangul itself saved.

Every tool output is first opened in Hangul and re-saved as HWPX, so what is
parsed here is "what Hangul sees", independent of any tool under test.
"""
from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET


def local(el) -> str:
    return el.tag.rsplit("}", 1)[-1]


def t_text(t) -> str:
    out = t.text or ""
    for ch in t:
        name = local(ch)
        if name == "tab":
            out += "\t"
        elif name == "lineBreak":
            out += "\n"
        elif name in ("fwSpace", "nbSpace"):
            out += " "
        out += ch.tail or ""
    return out


@dataclass
class Para:
    text: str
    para_pr: str
    runs: list[tuple[str, str]]  # (charPrIDRef, text)


@dataclass
class Cell:
    row: int
    col: int
    row_span: int
    col_span: int
    paras: list[Para] = field(default_factory=list)
    nested: list["Table"] = field(default_factory=list)
    pics: int = 0

    @property
    def text(self) -> str:
        return "\n".join(p.text for p in self.paras)


@dataclass
class Table:
    rows: int
    cols: int
    cells: dict[tuple[int, int], Cell] = field(default_factory=dict)


@dataclass
class Doc:
    tables: list[Table]
    body: list[str]            # text of top-level paragraphs (table cells excluded)
    char_pr: dict[str, dict]
    para_pr: dict[str, dict]
    pics_total: int


def parse_para(p, tables_out: list[Table] | None, cell: Cell | None) -> Para:
    runs: list[tuple[str, str]] = []
    for run in p:
        if local(run) != "run":
            continue
        cid = run.get("charPrIDRef", "")
        buf = ""
        for ch in run:
            name = local(ch)
            if name == "t":
                buf += t_text(ch)
            elif name == "tbl":
                tbl = parse_table(ch)
                if cell is not None:
                    cell.nested.append(tbl)
                elif tables_out is not None:
                    tables_out.append(tbl)
            elif name == "pic" and cell is not None:
                cell.pics += 1
        runs.append((cid, buf))
    return Para("".join(t for _, t in runs), p.get("paraPrIDRef", ""), runs)


def parse_table(tbl) -> Table:
    table = Table(int(tbl.get("rowCnt", "0")), int(tbl.get("colCnt", "0")))
    for tr in tbl:
        if local(tr) != "tr":
            continue
        for tc in tr:
            if local(tc) != "tc":
                continue
            addr = next(e for e in tc if local(e) == "cellAddr")
            span = next(e for e in tc if local(e) == "cellSpan")
            cell = Cell(int(addr.get("rowAddr")), int(addr.get("colAddr")),
                        int(span.get("rowSpan")), int(span.get("colSpan")))
            for sub in tc:
                if local(sub) != "subList":
                    continue
                for p in sub:
                    if local(p) == "p":
                        cell.paras.append(parse_para(p, None, cell))
            table.cells[(cell.row, cell.col)] = cell
    return table


def parse_header(xml: bytes) -> tuple[dict, dict]:
    root = ET.fromstring(xml)
    fonts: dict[str, str] = {}
    for ff in root.iter():
        if local(ff) == "fontface" and ff.get("lang") == "HANGUL":
            for f in ff:
                if local(f) == "font":
                    fonts[f.get("id")] = f.get("face")
    char_pr: dict[str, dict] = {}
    para_pr: dict[str, dict] = {}
    for el in root.iter():
        name = local(el)
        if name == "charPr":
            sig = {"height": el.get("height"), "color": el.get("textColor"), "shade": el.get("shadeColor"),
                   "bold": False, "italic": False, "font": None}
            for ch in el:
                cn = local(ch)
                if cn == "fontRef":
                    sig["font"] = fonts.get(ch.get("hangul"), ch.get("hangul"))
                elif cn == "bold":
                    sig["bold"] = True
                elif cn == "italic":
                    sig["italic"] = True
            char_pr[el.get("id")] = sig
        elif name == "paraPr":
            sig = {"align": None}
            for ch in el.iter():
                if local(ch) == "align":
                    sig["align"] = ch.get("horizontal")
                    break
            para_pr[el.get("id")] = sig
    return char_pr, para_pr


def load(path: str) -> Doc:
    with zipfile.ZipFile(path) as z:
        names = sorted((n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n)),
                       key=lambda n: int(re.search(r"\d+", n).group()))
        char_pr, para_pr = parse_header(z.read("Contents/header.xml"))
        tables: list[Table] = []
        body: list[str] = []
        pics = 0
        for n in names:
            data = z.read(n)
            pics += data.count(b"<hp:pic ")
            root = ET.fromstring(data)
            for p in root:
                if local(p) == "p":
                    body.append(parse_para(p, tables, None).text)
    return Doc(tables, body, char_pr, para_pr, pics)


def resolve(doc: Doc, nested_path: list[dict], table_index: int) -> Table:
    table = doc.tables[table_index]
    for step in nested_path:
        table = table.cells[(step["row"], step["col"])].nested[step["index"]]
    return table


def cell_format(doc: Doc, cell: Cell, only_text_runs: bool) -> list[dict]:
    """Distinct (char shape, alignment) signatures used in a cell."""
    seen: list[dict] = []
    for p in cell.paras:
        align = doc.para_pr.get(p.para_pr, {}).get("align")
        for cid, txt in p.runs:
            if only_text_runs and not txt.strip():
                continue
            sig = dict(doc.char_pr.get(cid, {"missing": cid}))
            sig["align"] = align
            if sig not in seen:
                seen.append(sig)
    return seen
