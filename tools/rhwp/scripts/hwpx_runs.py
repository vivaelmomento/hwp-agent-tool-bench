"""Read-only: show charPr (bold/size/color/font) of the run holding given text in an HWPX,
plus the charPr of the empty run in the cell right after a label cell (for blank inputs).
usage: hwpx_runs.py <file.hwpx> <text>..."""
import re, sys, zipfile
sys.stdout.reconfigure(encoding='utf-8')
z = zipfile.ZipFile(sys.argv[1])
header = z.read('Contents/header.xml').decode('utf-8')
secs = [n for n in z.namelist() if re.match(r'Contents/section\d+\.xml', n)]
xml = ''.join(z.read(n).decode('utf-8') for n in sorted(secs))

def charpr(i):
    m = re.search(r'<hh:charPr id="%s".*?</hh:charPr>' % i, header, re.S)
    if not m:
        return None
    c = m.group(0)
    h = re.search(r'height="(\d+)"', c).group(1)
    col = re.search(r'textColor="([^"]+)"', c).group(1)
    font = re.search(r'<hh:fontRef hangul="(\d+)"', c)
    return {'id': i, 'height': h, 'color': col, 'bold': '<hh:bold' in c, 'italic': '<hh:italic' in c,
            'fontRef_hangul': font.group(1) if font else None}

for text in sys.argv[2:]:
    for m in re.finditer(re.escape(text), xml):
        # nearest preceding run start
        start = xml.rfind('<hp:run ', 0, m.start())
        run = re.match(r'<hp:run charPrIDRef="(\d+)"', xml[start:])
        para = xml.rfind('<hp:p ', 0, m.start())
        pp = re.match(r'<hp:p [^>]*paraPrIDRef="(\d+)"', xml[para:])
        print(repr(text), 'charPr', charpr(run.group(1)) if run else None, 'paraPr', pp.group(1) if pp else None)
        break
    else:
        print(repr(text), 'not found')
