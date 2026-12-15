"""Read-only: from the first occurrence of an anchor text, list the next N runs
(charPr id, bold, height, text) in an HWPX section. usage: hwpx_after.py <file> <anchor> [N]"""
import re, sys, zipfile
sys.stdout.reconfigure(encoding='utf-8')
z = zipfile.ZipFile(sys.argv[1])
header = z.read('Contents/header.xml').decode('utf-8')
secs = sorted(n for n in z.namelist() if re.match(r'Contents/section\d+\.xml', n))
xml = ''.join(z.read(n).decode('utf-8') for n in secs)
anchor, n = sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 8
i = xml.find(anchor)
if i < 0:
    sys.exit('anchor not found')
i = xml.rfind('<hp:run ', 0, i)
def cp(cid):
    m = re.search(r'<hh:charPr id="%s".*?</hh:charPr>' % cid, header, re.S)
    c = m.group(0)
    return 'h=%s bold=%s color=%s' % (re.search(r'height="(\d+)"', c).group(1), '<hh:bold' in c,
                                       re.search(r'textColor="([^"]+)"', c).group(1))
for m in list(re.finditer(r'<hp:run charPrIDRef="(\d+)"\s*(/>|>(.*?)</hp:run>)', xml[i:i + 60000], re.S))[:n]:
    texts = ''.join(re.findall(r'<hp:t>(.*?)</hp:t>', m.group(3) or '', re.S))
    print(m.group(1), cp(m.group(1)), repr(texts[:40]))
