"""Read-only analysis: how much of the HWPX package / section XML did python-hwpx rewrite?

Usage: python -I analyze_xml.py <original.hwpx> <edited.hwpx> [report.json]
Compares ZIP entries (payload bytes and local-record bytes), then token-diffs every changed XML part and
locates each changed hunk in its enclosing <hp:tc> (cell address + cell text before/after).
"""

from __future__ import annotations

import difflib
import json
import re
import sys
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")

TOKEN = re.compile(r"<[^>]*>|[^<]+")
TEXT_T = re.compile(r"<hp:t(?:\s[^>]*)?>([^<]*)</hp:t>|<hp:t(?:\s[^>]*)?/>")


def tokens(s: str):
    return TOKEN.findall(s)


def local_record(zf: zipfile.ZipFile, info: zipfile.ZipInfo, raw: bytes) -> bytes:
    off = info.header_offset
    name_len = int.from_bytes(raw[off + 26: off + 28], "little")
    extra_len = int.from_bytes(raw[off + 28: off + 30], "little")
    start = off + 30 + name_len + extra_len
    return raw[off: start + info.compress_size]


def enclosing_cell(src: str, pos: int):
    """Find the innermost <hp:tc ...> that contains character position pos (by scanning backwards)."""
    depth = 0
    i = pos
    while True:
        a = src.rfind("<hp:tc", 0, i)
        b = src.rfind("</hp:tc>", 0, i)
        if a == -1:
            return None
        if b > a:
            depth += 1
            i = b
            continue
        if depth:
            depth -= 1
            i = a
            continue
        # find matching end
        j = a
        d = 0
        for m in re.finditer(r"<hp:tc[\s>]|</hp:tc>", src[a:]):
            if m.group().startswith("</"):
                d -= 1
                if d == 0:
                    j = a + m.end()
                    break
            else:
                d += 1
        return a, j


def cell_summary(xml: str):
    addr = re.search(r'<hp:cellAddr colAddr="(\d+)" rowAddr="(\d+)"', xml)
    # only the cell's own text before any nested table
    own = xml.split("<hp:tbl", 1)[0]
    text = "".join(m.group(1) or "" for m in TEXT_T.finditer(own))
    return (int(addr.group(2)), int(addr.group(1))) if addr else None, text


def main():
    a_path, b_path = Path(sys.argv[1]), Path(sys.argv[2])
    out_json = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    raw_a, raw_b = a_path.read_bytes(), b_path.read_bytes()
    za, zb = zipfile.ZipFile(a_path), zipfile.ZipFile(b_path)
    names_a = [i.filename for i in za.infolist()]
    names_b = [i.filename for i in zb.infolist()]
    report = {"entries_order_same": names_a == names_b, "added": sorted(set(names_b) - set(names_a)),
              "removed": sorted(set(names_a) - set(names_b)), "entries": [], "parts": {}}
    for info in za.infolist():
        if info.filename not in names_b:
            continue
        ib = zb.getinfo(info.filename)
        pa, pb = za.read(info), zb.read(ib)
        rec_same = local_record(za, info, raw_a) == local_record(zb, ib, raw_b)
        report["entries"].append({"name": info.filename, "payload_identical": pa == pb, "local_record_identical": rec_same,
                                  "compress_type": (info.compress_type, ib.compress_type), "size": (len(pa), len(pb))})
        if pa != pb and info.filename.endswith(".xml"):
            sa, sb = pa.decode("utf-8"), pb.decode("utf-8")
            part = {"size_before": len(pa), "size_after": len(pb)}
            # prolog / root tag comparison
            part["xml_decl_same"] = sa.split("?>", 1)[0] == sb.split("?>", 1)[0]
            root_a = re.search(r"<(?!\?)[^>]+>", sa).group()
            root_b = re.search(r"<(?!\?)[^>]+>", sb).group()
            part["root_start_tag_same"] = root_a == root_b
            ta, tb = tokens(sa), tokens(sb)
            part["tokens"] = (len(ta), len(tb))
            sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
            hunks = []
            # char offsets of tokens in sa
            offs_a = [0]
            for t in ta:
                offs_a.append(offs_a[-1] + len(t))
            offs_b = [0]
            for t in tb:
                offs_b.append(offs_b[-1] + len(t))
            cells = {}
            outside = []
            for tag, i1, i2, j1, j2 in sm.get_opcodes():
                if tag == "equal":
                    continue
                pos_a = offs_a[i1]
                pos_b = offs_b[j1]
                span_a = enclosing_cell(sa, pos_a)
                span_b = enclosing_cell(sb, pos_b)
                h = {"op": tag, "before": "".join(ta[i1:i2])[:300], "after": "".join(tb[j1:j2])[:300]}
                if span_a and span_b:
                    key = (span_a[0], span_b[0])
                    if key not in cells:
                        addr_a, text_a = cell_summary(sa[span_a[0]:span_a[1]])
                        addr_b, text_b = cell_summary(sb[span_b[0]:span_b[1]])
                        cells[key] = {"span_a": span_a, "span_b": span_b, "addr": addr_a, "text_before": text_a[:120], "text_after": text_b[:120],
                                      "offset_before": span_a[0], "hunks": 0,
                                      "linesegarray_before": sa[span_a[0]:span_a[1]].split("<hp:tbl", 1)[0].count("<hp:linesegarray"),
                                      "linesegarray_after": sb[span_b[0]:span_b[1]].split("<hp:tbl", 1)[0].count("<hp:linesegarray")}
                    cells[key]["hunks"] += 1
                else:
                    outside.append(h)
                hunks.append(h)
            part["hunks"] = len(hunks)
            part["cells_touched"] = sorted(cells.values(), key=lambda c: c["offset_before"])
            part["hunks_outside_cells"] = outside
            # Strong check: remove touched cells' spans from both and compare the remainder byte-for-byte.
            def merged(spans):
                out = []
                for s0, e0 in sorted(spans):
                    if out and s0 < out[-1][1]:
                        out[-1] = (out[-1][0], max(out[-1][1], e0))
                    else:
                        out.append((s0, e0))
                return out
            rem_a, rem_b = [], []
            last = 0
            for s0, e0 in merged([c["span_a"] for c in cells.values()]):
                rem_a.append(sa[last:s0]); last = e0
            rem_a.append(sa[last:])
            last = 0
            for s0, e0 in merged([c["span_b"] for c in cells.values()]):
                rem_b.append(sb[last:s0]); last = e0
            rem_b.append(sb[last:])
            for c in cells.values():
                c.pop("span_a"); c.pop("span_b")
            part["remainder_identical_outside_touched_cells"] = "".join(rem_a) == "".join(rem_b)
            part["linesegarray_total"] = (sa.count("<hp:linesegarray"), sb.count("<hp:linesegarray"))
            part["dirty_attr_count"] = (sa.count('dirty="1"'), sb.count('dirty="1"'))
            report["parts"][info.filename] = part
    txt = json.dumps(report, ensure_ascii=False, indent=1)
    if out_json:
        out_json.write_text(txt, encoding="utf-8")
    print(txt[:12000])


if __name__ == "__main__":
    main()
