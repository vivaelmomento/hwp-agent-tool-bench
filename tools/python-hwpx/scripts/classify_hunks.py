"""Read-only: classify every changed hunk of Contents/section0.xml between original and edited C.

Usage: python -I classify_hunks.py <original.hwpx> <edited.hwpx>
Normalizes CRLF->LF in the original first (XML parsers do the same on read), then token-diffs and
puts each hunk into one of: tc-dirty flag, linesegarray dropped (and what precedes it), text/run edit.
"""

import difflib
import re
import sys
import zipfile
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
TOKEN = re.compile(r"<[^>]*>|[^<]+")

a = zipfile.ZipFile(sys.argv[1]).read("Contents/section0.xml")
b = zipfile.ZipFile(sys.argv[2]).read("Contents/section0.xml")
print("CR chars in original:", a.count(b"\r"), "in edited:", b.count(b"\r"))
a_norm = a.replace(b"\r\n", b"\n")
print("original with CRLF->LF equals edited:", a_norm == b)
ta = TOKEN.findall(a_norm.decode("utf-8"))
tb = TOKEN.findall(b.decode("utf-8"))
sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
kinds = Counter()
lsa_context = []
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        continue
    before, after = "".join(ta[i1:i2]), "".join(tb[j1:j2])
    if before.startswith("<hp:tc ") and after.startswith("<hp:tc ") and before.replace('dirty="0"', 'dirty="1"') == after:
        kinds["tc dirty 0->1"] += 1
    elif tag == "delete" and before.startswith("<hp:linesegarray>") and before.endswith("</hp:linesegarray>"):
        prev = "".join(ta[max(0, i1 - 3):i1])
        inside_cell_paragraph = None
        # find whether the paragraph holding this cache holds a table: look back to the paragraph start
        k = i1 - 1
        depth = 0
        holds_table = False
        while k >= 0:
            t = ta[k]
            if t.startswith("</hp:p>"):
                depth += 1
            elif t.startswith("<hp:p ") or t == "<hp:p>":
                if depth == 0:
                    break
                depth -= 1
            elif t.startswith("<hp:tbl") and depth == 0:
                holds_table = True
            k -= 1
        # is that paragraph inside a cell (subList)?
        kinds["linesegarray dropped (paragraph holds a table)" if holds_table else "linesegarray dropped (text paragraph)"] += 1
        lsa_context.append((holds_table, prev[-120:]))
    else:
        kinds["text/run edit"] += 1
print(dict(kinds))
for holds, prev in lsa_context:
    print("  lsa dropped, holds_table=", holds, "| preceded by:", prev)
