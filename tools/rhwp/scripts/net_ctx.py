"""Print printable context around selected byte patterns in rhwp.exe."""
import re, sys
b = open(sys.argv[1], 'rb').read()
for pat in sys.argv[2:]:
    print('######', pat)
    seen = 0
    for m in re.finditer(pat.encode(), b):
        s = max(0, m.start() - 160); e = m.end() + 160
        chunk = b[s:e]
        txt = re.sub(rb'[^\x20-\x7e]+', b' | ', chunk).decode('latin-1')
        print('  >', txt)
        seen += 1
        if seen >= 6: break
