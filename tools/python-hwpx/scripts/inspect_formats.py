"""Read-only: compare cell paragraph/char shape refs and table flow flags between form, answer and our output."""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
ROOT = Path(__file__).resolve().parents[3]
from hwpx import HwpxDocument  # noqa: E402


def describe(path, table_i, cells):
    doc = HwpxDocument.open(path)
    t = doc.tables.all[table_i]
    print(f"--- {path.name} table {table_i}: rows={t.row_count} cols={t.column_count} treat_as_char={t.treat_as_char} page_split={t.page_split}")
    for (r, c) in cells:
        cell = t.cell(r, c)
        for k, p in enumerate(cell.paragraphs[:4]):
            runs = [(run.char_pr_id_ref, (run.text or "")[:14]) for run in p.runs][:3]
            print(f"  ({r},{c}) p{k} paraPr={p.para_pr_id_ref} style={p.style_id_ref} runs={runs}")
        if len(cell.paragraphs) > 4:
            print(f"  ... {len(cell.paragraphs)} paragraphs")
    return doc


if __name__ == "__main__":
    cells_a = [(1, 1), (1, 3), (2, 1), (3, 1), (5, 1)]
    describe(ROOT / "inputs/A_form.hwp", 1, cells_a)
    describe(ROOT / "inputs/A_answer.hwp", 1, cells_a)
    describe(ROOT / "outputs/python-hwpx/A.hwpx", 1, cells_a)
    describe(ROOT / "inputs/D1_summary.hwp", 0, [(2, 4), (6, 1)])
    d = describe(ROOT / "outputs/python-hwpx/D1.hwpx", 0, [(2, 4), (7, 1), (8, 0)])
    t = d.tables.all[0]
    print("D1 col0 anchors:", [t.cell_map[r][0].anchor for r in range(t.row_count)])
    print("D1 rows text:", [[t.cell(r, c).text.replace("\n", "/")[:10] for c in range(t.column_count)] for r in range(t.row_count)])
