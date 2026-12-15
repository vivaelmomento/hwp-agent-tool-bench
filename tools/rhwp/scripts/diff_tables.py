"""Diff every table cell (incl. nested) between two documents via `rhwp export-tables`."""
import json, os, subprocess, sys
RHWP = os.path.join(os.path.dirname(__file__), '..', '..', 'rhwp-cli', 'rhwp', 'rhwp.exe')
ENV = dict(os.environ, RHWP_WEBFONT_OFFLINE='1')

def load(p):
    out = subprocess.run([RHWP, 'export-tables', p, '--json'], capture_output=True, env=ENV).stdout
    return json.loads(out.decode('utf-8'))

def walk(t, path, out):
    for c in t['cells']:
        out[(path, c['row'], c['col'], c['rowSpan'], c['colSpan'])] = c['text']
        for i, n in enumerate(c.get('nested', [])):
            walk(n, f"{path}/{c['row']},{c['col']}/{i}", out)

sys.stdout.reconfigure(encoding='utf-8')
a, b = load(sys.argv[1]), load(sys.argv[2])
da, db = {}, {}
for t in a['tables']: walk(t, str(t['index']), da)
for t in b['tables']: walk(t, str(t['index']), db)
print(f"tables {a['tableCount']}->{b['tableCount']} cells {len(da)}->{len(db)}")
for k in sorted(set(da) | set(db), key=str):
    if da.get(k) != db.get(k):
        print(' ', k, repr(da.get(k))[:50], '->', repr(db.get(k))[:70])
