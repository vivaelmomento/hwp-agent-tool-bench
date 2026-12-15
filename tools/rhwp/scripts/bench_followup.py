"""Follow-up checks on document A with rhwp only.

(2) table 1: treat-as-char off (+ horzAlign Center to keep the centred position),
    page-break setting kept  -> outputs/rhwp/A_plus.hwp
(3) cells (1, r2c1) and (1, r3c1): paragraph alignment justify (same file)
(1) is a search for a "no line-layout cache / reflow" option; it has no output.

Verification uses rhwp dump (table common attrs, cell ps_id), rhwp export-hwpx
(paraPr align in header.xml, read-only) and export-tables diff.
usage: python -I bench_followup.py
"""
import json
import os
import re
import subprocess
import sys
import time
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
RHWP = os.path.join(ROOT, 'tools', 'rhwp-cli', 'rhwp', 'rhwp.exe')
WORK = os.path.join(ROOT, 'tools', 'rhwp', 'work')
OUT = os.path.join(ROOT, 'outputs', 'rhwp')
ENV = dict(os.environ, RHWP_WEBFONT_OFFLINE='1')


def run(*args):
    t0 = time.perf_counter()
    p = subprocess.run([RHWP, *map(str, args)], capture_output=True, env=ENV, cwd=WORK)
    return {'cmd': 'rhwp ' + ' '.join(os.path.relpath(a, ROOT) if os.path.isabs(str(a)) else str(a) for a in args),
            'rc': p.returncode, 'secs': round(time.perf_counter() - t0, 3),
            'out': p.stdout.decode('utf-8', 'replace').strip(), 'err': p.stderr.decode('utf-8', 'replace').strip()}


def table_attrs(path):
    out = run('dump', path, '--section', '0', '--para', '2')['out']
    head = re.search(r'\[0\] 표: .*', out).group(0)
    common = ' / '.join(re.findall(r'\[0\]   \[common\] .*', out)[:2])
    cells = {}
    for m in re.finditer(r'셀\[\d+\] r=(\d+),c=(\d+).*\n\s+\[0\]\s+p\[0\] ps_id=(\d+)', out):
        cells[(int(m.group(1)), int(m.group(2)))] = int(m.group(3))
    return head.strip(), common.strip(), cells


def para_align(path, ps_ids):
    hwpx = os.path.join(WORK, os.path.splitext(os.path.basename(path))[0] + '_check.hwpx')
    run('export-hwpx', path, hwpx)
    h = zipfile.ZipFile(hwpx).read('Contents/header.xml').decode('utf-8')
    res = {}
    for pid in ps_ids:
        m = re.search(r'<hh:paraPr id="%d".*?</hh:paraPr>' % pid, h, re.S)
        a = re.search(r'<hh:align horizontal="(\w+)"', m.group(0)) if m else None
        res[pid] = a.group(1) if a else None
    os.remove(hwpx)
    return res


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    src = os.path.join(OUT, 'A.hwp')
    s1 = os.path.join(WORK, 'Aplus_01.hwp')
    s2 = os.path.join(WORK, 'Aplus_02.hwp')
    dst = os.path.join(OUT, 'A_plus.hwp')
    steps = [
        run('edit', 'set-table-props', src, '--table', 1, '--props', '{"treatAsChar":false,"horzAlign":"Center"}', '-o', s1, '--json'),
        run('edit', 'apply-para-format-in-cell', s1, '--table', 1, '--row', 2, '--col', 1,
            '--props', '{"alignment":"justify"}', '-o', s2, '--json'),
        run('edit', 'apply-para-format-in-cell', s2, '--table', 1, '--row', 3, '--col', 1,
            '--props', '{"alignment":"justify"}', '-o', dst, '--json'),
    ]
    rep = {'steps': [{k: (v[:300] if isinstance(v, str) else v) for k, v in s.items()} for s in steps],
           'edit_secs': round(sum(s['secs'] for s in steps), 3)}

    h0, c0, cells0 = table_attrs(src)
    h1, c1, cells1 = table_attrs(dst)
    rep['table_before'] = [h0, c0]
    # A.hwp (tac=true, centred paragraph) renders table 1 at x=98.8 px on page 2 in rhwp's layout
    rep['table_after'] = [h1, c1]
    ids = sorted({cells0[(2, 1)], cells0[(3, 1)], cells1[(2, 1)], cells1[(3, 1)], cells1[(1, 1)]})
    al0 = para_align(src, [cells0[(2, 1)], cells0[(3, 1)]])
    al1 = para_align(dst, ids)
    rep['cell_paragraph_shapes'] = {
        'r2c1': {'before': [cells0[(2, 1)], al0[cells0[(2, 1)]]], 'after': [cells1[(2, 1)], al1[cells1[(2, 1)]]]},
        'r3c1': {'before': [cells0[(3, 1)], al0[cells0[(3, 1)]]], 'after': [cells1[(3, 1)], al1[cells1[(3, 1)]]]},
        'r1c1 (untouched, same ps as before)': [cells0[(1, 1)], cells1[(1, 1)]],
    }
    rep['other_cells_ps_unchanged'] = all(cells0[k] == cells1[k] for k in cells0 if k not in ((2, 1), (3, 1)))
    # text unchanged?
    d = subprocess.run([sys.executable, '-I', os.path.join(os.path.dirname(__file__), 'diff_tables.py'), src, dst],
                       capture_output=True)
    rep['cell_text_diff_vs_A'] = d.stdout.decode('utf-8', 'replace').strip()
    info = json.loads(run('info', dst, '--json')['out'])
    rep['rhwp_page_count'] = info.get('pageCount')
    # rhwp's own layout: does table 1 now break across pages?
    rt = os.path.join(WORK, 'rt_Aplus')
    run('export-render-tree', dst, '-o', rt)
    spans = []
    for fn in sorted(os.listdir(rt)):
        page = json.load(open(os.path.join(rt, fn), encoding='utf-8'))

        def walk(n):
            if n.get('type') == 'Table' and n.get('pi') == 2:
                b = n['bbox']
                spans.append({'page_file': fn, 'x': b['x'], 'y': b['y'], 'bottom': round(b['y'] + b['h'], 1),
                              'page_h': page['bbox']['h']})
            for c in n.get('children', []):
                walk(c)
        walk(page)
    rep['rhwp_layout_table1_fragments'] = spans
    json.dump(rep, open(os.path.join(WORK, 'followup_results.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
