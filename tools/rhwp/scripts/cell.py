"""Print cells from `rhwp export-tables --json` output.
usage: cell.py <file> <table[/r,c/i...]> [row col]   (reads JSON via rhwp)"""
import json, os, subprocess, sys
RHWP = os.path.join(os.path.dirname(__file__), '..', '..', 'rhwp-cli', 'rhwp', 'rhwp.exe')
env = dict(os.environ, RHWP_WEBFONT_OFFLINE='1')

def tables(path):
    out = subprocess.run([RHWP, 'export-tables', path, '--json'], capture_output=True, env=env)
    if out.returncode:
        sys.exit(out.stderr.decode('utf-8', 'replace'))
    return json.loads(out.stdout.decode('utf-8'))

def resolve(doc, addr):
    parts = addr.split('/')
    t = doc['tables'][int(parts[0])]
    i = 1
    while i < len(parts):
        r, c = map(int, parts[i].split(','))
        idx = int(parts[i + 1])
        cell = next(x for x in t['cells'] if x['row'] == r and x['col'] == c)
        t = cell['nested'][idx]
        i += 2
    return t

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    doc = tables(sys.argv[1])
    t = resolve(doc, sys.argv[2])
    if len(sys.argv) > 4:
        r, c = int(sys.argv[3]), int(sys.argv[4])
        for x in t['cells']:
            if x['row'] == r and x['col'] == c:
                print(json.dumps(x['text'], ensure_ascii=False))
    else:
        print('rows', t['rows'], 'cols', t['cols'])
        for x in t['cells']:
            print(x['row'], x['col'], x.get('rowSpan'), x.get('colSpan'), json.dumps(x['text'], ensure_ascii=False)[:100])
