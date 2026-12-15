"""Builds the result matrix from outputs/<tool>/verify/*.json and report.json.

Usage: python harness/summarize.py  -> prints Markdown, writes outputs/summary.json
Grades (lead verification through Hangul 2024, not the tools' own claims):
  O  opens with no dialog, every operation correct, nothing else changed, same file format
  P  opens, but operations partly done / other text changed / file format changed
  X  does not open in Hangul, or no operation took effect, or no output
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ["pyhwpx", "rhwp", "hwp-mcp", "kordoc", "hwpilot", "python-hwpx",
         "extras/hwpx-mcp", "extras/hwpx-skill", "extras/hwpxskill"]
DOCS = ["A", "B", "C", "D1", "D2", "E"]
MARK = {"O": "○", "P": "△", "X": "×", "-": "–"}


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def grade(v: dict | None) -> tuple[str, str]:
    if v is None or not v.get("exists"):
        return "-", "출력 없음"
    h = v.get("hangul", {})
    if not h.get("opened"):
        return "X", "한글에서 안 열림" + ("(손상 경고 창)" if h.get("dialogs") else "")
    notes = []
    if h.get("dialogs"):
        notes.append(f"열 때 경고 창 {len(h['dialogs'])}개")
    o = v.get("ops")
    if o is None:
        return "X", "구조 검사 실패: " + str(v.get("ops_error", ""))[:60]
    ok, total = o["ops_ok"], o["ops_total"]
    notes.insert(0, f"연산 {ok}/{total}")
    if o["whitespace_only"]:
        notes.append(f"공백만 다름 {len(o['whitespace_only'])}")
    if o["unexpected_changes"]:
        notes.append(f"다른 곳 글자 바뀜 {o['unexpected_changes']}")
    f = v.get("format", {})
    if f.get("cells_format_changed"):
        notes.append(f"서식 달라진 칸 {f['cells_format_changed']}")
    pages = f"{h.get('pages')}쪽"
    if h.get("pages") != v.get("pages_base"):
        pages += f"(원본 {v.get('pages_base')})"
    notes.append(pages)
    if v.get("format_changed"):
        notes.append("형식 바뀜→" + Path(v["file"]).suffix)
    ref = v.get("vs_hangul_typed")
    if ref is not None:
        if ref["pages_base"] != ref["pages_out"]:
            notes.append(f"한글 직접 입력본과 쪽수 다름({ref['pages_base']})")
        elif ref["changed_pages"]:
            notes.append(f"한글 직접 입력본과 다른 쪽 {len(ref['changed_pages'])}")
        else:
            notes.append("한글 직접 입력본과 픽셀 동일")
    if ok == 0:
        return "X", ", ".join(notes)
    perfect = (ok == total and not o["unexpected_changes"] and not v.get("format_changed")
               and not h.get("dialogs"))
    return ("O" if perfect else "P"), ", ".join(notes)


def main() -> None:
    summary: dict = {}
    for tool in TOOLS:
        rep = load(ROOT / "outputs" / tool / "report.json") or {}
        row = {}
        for doc in DOCS:
            v = load(ROOT / "outputs" / tool / "verify" / f"{doc}.json")
            g, note = grade(v)
            secs = (rep.get("docs", {}).get(doc) or {}).get("seconds")
            row[doc] = {"grade": g, "note": note, "tool_seconds": secs,
                        "self_status": (rep.get("docs", {}).get(doc) or {}).get("status")}
        summary[tool] = {"version": rep.get("version"), "docs": row}
    (ROOT / "outputs" / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    out = sys.stdout
    out.write("| 도구 | " + " | ".join(DOCS) + " |\n|---|" + "---|" * len(DOCS) + "\n")
    for tool, data in summary.items():
        cells = []
        for doc in DOCS:
            d = data["docs"][doc]
            cells.append(f"{MARK[d['grade']]} {d['note']}")
        out.write(f"| {tool} | " + " | ".join(cells) + " |\n")


if __name__ == "__main__":
    main()
