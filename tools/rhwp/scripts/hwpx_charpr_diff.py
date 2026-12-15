"""Read-only: zip the run sequences of two HWPX files and list runs whose charPr differs
(with bold/height of each side). usage: hwpx_charpr_diff.py <a.hwpx> <b.hwpx>"""
import re, sys, zipfile
sys.stdout.reconfigure(encoding='utf-8')

def load(p):
    z = zipfile.ZipFile(p)
    header = z.read('Contents/header.xml').decode('utf-8')
    secs = sorted(n for n in z.namelist() if re.match(r'Contents/section\d+\.xml', n))
    xml = ''.join(z.read(n).decode('utf-8') for n in secs)
    cps = {}
    for m in re.finditer(r'<hh:charPr id="(\d+)".*?</hh:charPr>', header, re.S):
        c = m.group(0)
        cps[m.group(1)] = (re.search(r'height="(\d+)"', c).group(1), '<hh:bold' in c,
                           re.search(r'textColor="([^"]+)"', c).group(1), '<hh:italic' in c)
    runs = [(m.group(1), ''.join(re.findall(r'<hp:t>(.*?)</hp:t>', m.group(3) or '', re.S)))
            for m in re.finditer(r'<hp:run charPrIDRef="(\d+)"\s*(/>|>(.*?)</hp:run>)', xml, re.S)]
    return runs, cps

import difflib
ra, ca = load(sys.argv[1])
rb, cb = load(sys.argv[2])
strip = lambda t: re.sub('<[^>]+>', '', t)
ta = [strip(t) for _, t in ra]
tb = [strip(t) for _, t in rb]
print('runs', len(ra), len(rb))
sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
same_text_fmt_changed, text_changed = [], []
for op, a0, a1, b0, b1 in sm.get_opcodes():
    if op == 'equal':
        for i, j in zip(range(a0, a1), range(b0, b1)):
            if ca[ra[i][0]] != cb[rb[j][0]]:
                same_text_fmt_changed.append((ra[i], rb[j]))
    elif op == 'replace':
        for i, j in zip(range(a0, a1), range(b0, b1)):
            text_changed.append((ra[i], rb[j]))
fmt = lambda c: f"h={c[0]} bold={c[1]} color={c[2]} italic={c[3]}"
print('runs with changed text:', len(text_changed))
for (ia, xa), (ib, xb) in text_changed:
    flag = '' if ca[ia] == cb[ib] else '   <-- charPr changed'
    print(f'  [{ia}] {fmt(ca[ia])} {strip(xa)[:22]!r} -> [{ib}] {fmt(cb[ib])} {strip(xb)[:30]!r}{flag}')
print('unchanged-text runs whose charPr changed:', len(same_text_fmt_changed))
for (ia, xa), (ib, xb) in same_text_fmt_changed[:15]:
    print(f'  [{ia}] {fmt(ca[ia])} -> [{ib}] {fmt(cb[ib])} | {strip(xa)[:30]!r}')
