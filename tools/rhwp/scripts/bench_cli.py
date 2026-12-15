"""Drive rhwp v0.9.2 CLI over tasks/tasks.json documents A, B, C, D1, D2, E.

Only rhwp.exe is used for reading and writing documents. Python here only
orchestrates subprocess calls, measures wall time and records results.

usage: python -I bench_cli.py [A B C D1 D2 E]
"""
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
RHWP = os.path.join(ROOT, 'tools', 'rhwp-cli', 'rhwp', 'rhwp.exe')
WORK = os.path.join(ROOT, 'tools', 'rhwp', 'work')
OUT = os.path.join(ROOT, 'outputs', 'rhwp')
TASKS = json.load(open(os.path.join(ROOT, 'tasks', 'tasks.json'), encoding='utf-8'))
# Webfont download is only used by SVG/PNG/PDF rendering; force offline anyway.
ENV = dict(os.environ, RHWP_WEBFONT_OFFLINE='1')

os.makedirs(WORK, exist_ok=True)
os.makedirs(OUT, exist_ok=True)
LOG = open(os.path.join(WORK, 'cli_log.jsonl'), 'a', encoding='utf-8')


def rhwp(*args, kind='edit'):
    """Run rhwp; return dict(rc, secs, out (parsed JSON or text), err)."""
    t0 = time.perf_counter()
    p = subprocess.run([RHWP, *map(str, args)], capture_output=True, env=ENV, cwd=WORK)
    secs = time.perf_counter() - t0
    out = p.stdout.decode('utf-8', 'replace')
    err = p.stderr.decode('utf-8', 'replace')
    try:
        parsed = json.loads(out) if out.strip().startswith('{') else out
    except json.JSONDecodeError:
        parsed = out
    rec = {'args': [str(a) for a in args], 'rc': p.returncode, 'secs': round(secs, 3),
           'kind': kind, 'stdout': out[:600], 'stderr': err[:600]}
    LOG.write(json.dumps(rec, ensure_ascii=False) + '\n')
    LOG.flush()
    return {'rc': p.returncode, 'secs': secs, 'out': parsed, 'err': err.strip() or (out.strip() if p.returncode else '')}


def addr(table, nested):
    s = str(table)
    for n in nested:
        s += f"/{n['row']},{n['col']}/{n['index']}"
    return s


class Doc:
    def __init__(self, key, src, ext):
        self.key = key
        self.ext = ext
        self.n = 0
        self.cur = os.path.join(WORK, f'{key}_00{ext}')
        shutil.copyfile(os.path.join(ROOT, src), self.cur)
        self.edit_secs = 0.0
        self.lookup_secs = {'address': 0.0, 'verify': 0.0, 'read': 0.0}
        self.calls = 0
        self.ops = []

    def nxt(self):
        self.n += 1
        return os.path.join(WORK, f'{self.key}_{self.n:02d}{self.ext}')

    def edit(self, sub, *args):
        out = self.nxt()
        r = rhwp('edit', sub, self.cur, *args, '-o', out, '--json')
        self.edit_secs += r['secs']
        self.calls += 1
        if r['rc'] == 0 and os.path.exists(out):
            self.cur = out
        return r

    def lookup(self, *args, purpose='address'):
        r = rhwp(*args, kind='lookup:' + purpose)
        self.lookup_secs[purpose] += r['secs']
        self.calls += 1
        return r

    def tables(self, purpose='address'):
        r = self.lookup('export-tables', self.cur, '--json', purpose=purpose)
        return r['out']

    def record(self, op, ok, why='', **extra):
        self.ops.append({'op': op, 'ok': ok, 'why': why, **extra})

    # ---------- table helpers ----------
    @staticmethod
    def resolve(doc, table, nested):
        t = doc['tables'][table]
        path = []
        top = t
        for n in nested:
            cells = t['cells']
            lin = next(i for i, c in enumerate(cells) if c['row'] == n['row'] and c['col'] == n['col'])
            path.append(lin)
            t = cells[lin]['nested'][n['index']]
        return top, t, path

    def cell_text(self, table, nested, row, col, doc=None):
        doc = doc or self.tables('verify')
        _, t, _ = self.resolve(doc, table, nested)
        for c in t['cells']:
            if c['row'] == row and c['col'] == col:
                return c['text']
        return None

    # ---------- operations ----------
    def set_cell(self, op):
        a = addr(op['table'], op['nested'])
        r, c = op['row'], op['col']
        lines = op['value'].split('\n')
        label = f"set_cell {a} ({r},{c}) {op.get('label', '')}" + (' [--keep-style]' if op.get('keep_style') else '')
        extra = ['--keep-style'] if op.get('keep_style') else []
        res = self.edit('set-cell', '--table', a, '--row', r, '--col', c, '--text', lines[0], *extra)
        if res['rc'] != 0:
            self.record(label, False, res['err'])
            return
        overflow = res['out'].get('overflow') if isinstance(res['out'], dict) else None
        # set-cell writes paragraph 0 and only *empties* the cell's other
        # paragraphs; export-tables trims trailing empty paragraphs so the
        # leftovers are invisible there. Merge them away until out of range.
        merged = 0
        for _ in range(60):
            m = self.edit('merge-paragraph-in-cell', '--table', a, '--row', r, '--col', c, '--cell-para', 1)
            if m['rc'] != 0:
                if '범위를 벗어났습니다' not in m['err']:
                    self.record(label, False, 'merge leftover paragraph: ' + m['err'])
                    return
                break
            merged += 1
        for i in range(1, len(lines)):
            prev = lines[i - 1]
            s = self.edit('split-paragraph-in-cell', '--table', a, '--row', r, '--col', c,
                          '--cell-para', i - 1, '--offset', len(prev))
            if s['rc'] != 0:
                self.record(label, False, f'split line {i}: ' + s['err'])
                return
            if lines[i]:
                s = self.edit('insert-text-in-cell', '--table', a, '--row', r, '--col', c,
                              '--cell-para', i, '--offset', 0, '--text', lines[i])
                if s['rc'] != 0:
                    self.record(label, False, f'insert line {i}: ' + s['err'])
                    return
        got = self.cell_text(op['table'], op['nested'], r, c)
        ok = got == op['value']
        self.record(label, ok, '' if ok else f'readback mismatch: {got!r}',
                    paragraphs=len(lines), leftover_paragraphs_merged=merged, overflow=overflow)

    def _match_in_cell(self, doc, m, table, nested, row, col):
        # search match: paragraph = body paragraph holding the top table;
        # cellPath[i] = {control: table ctrl in parent para, cell: linear cell idx,
        #                paragraph: para inside that cell}. Top-level-only matches
        # carry just `cell` (no cellPath).
        top, t, path = self.resolve(doc, table, nested)
        cp = m.get('cellPath') or ([m['cell']] if m.get('cell') else [])
        if not cp:
            return False
        if (m.get('section'), m.get('paragraph'), cp[0].get('control')) != \
                (top['section'], top['paragraph'], top['control']):
            return False
        if nested:
            key = lambda e: (e.get('cell'), e.get('control'), e.get('paragraph'))
            if [key(e) for e in cp[:-1]] != [key(e) for e in t.get('containerPath', [])]:
                return False
        lin = next((i for i, c in enumerate(t['cells']) if c['row'] == row and c['col'] == col), None)
        return [p.get('cell') for p in cp] == path + [lin]

    def replace_in_cell(self, op):
        a = addr(op['table'], op['nested'])
        r, c = op['row'], op['col']
        label = f"replace_in_cell {a} ({r},{c}) {op['find']!r}->{op['replace']!r}"
        doc = self.tables()
        before = self.cell_text(op['table'], op['nested'], r, c, doc)
        s = self.lookup('search', self.cur, op['find'], '--json')
        if s['rc'] != 0:
            self.record(label, False, 'search: ' + s['err'])
            return
        matches = s['out']['matches']
        hits = [k for k, m in enumerate(matches) if self._match_in_cell(doc, m, op['table'], op['nested'], r, c)]
        if len(hits) != 1:
            self.record(label, False, f'search found {len(matches)} matches, {len(hits)} in target cell',
                        cell_before=before)
            return
        k = hits[0]
        res = self.edit('replace-text', '--find', op['find'], '--replace', op['replace'], '--occurrence', k)
        if res['rc'] != 0:
            self.record(label, False, res['err'])
            return
        doc2 = self.tables('verify')
        after = self.cell_text(op['table'], op['nested'], r, c, doc2)
        expect = before.replace(op['find'], op['replace'], 1)
        ok = after == expect
        self.record(label, ok, '' if ok else f'cell after {after!r} != expected {expect!r}',
                    doc_matches=len(matches), occurrence_used=k,
                    replaced=res['out'].get('replacedCount') if isinstance(res['out'], dict) else None)

    def replace_all(self, op):
        label = f"replace_all {op['find']!r}"
        s = self.lookup('search', self.cur, op['find'], '--json', purpose='verify')
        n_before = s['out']['matchCount'] if isinstance(s['out'], dict) else None
        res = self.edit('replace-text', '--find', op['find'], '--replace', op['replace'])
        if res['rc'] != 0:
            self.record(label, False, res['err'], expect=op['expect_count'], search_before=n_before)
            return
        o = res['out'] if isinstance(res['out'], dict) else {}
        reported = next((o[k] for k in ('replacedCount', 'replaced', 'count', 'replacements') if k in o), None)
        ok = reported == op['expect_count'] or (reported is None and n_before == op['expect_count'])
        self.record(label, ok, '' if ok else f'count {reported} (search {n_before}) != expect {op["expect_count"]}',
                    expect=op['expect_count'], reported=reported, search_before=n_before, envelope_keys=sorted(o))

    def insert_row(self, op):
        label = f"insert_row table {op['table']} below row {op['below_row']}"
        br = op['below_row']
        before = self.tables()['tables'][op['table']]
        # vertical merges whose last row is the reference row
        edge = [c for c in before['cells'] if c['rowSpan'] > 1 and c['row'] + c['rowSpan'] - 1 == br]
        res = self.edit('insert-row', '--table', op['table'], '--row', br, '--below')
        if res['rc'] != 0:
            self.record(label, False, res['err'])
            return
        after = self.tables()['tables'][op['table']]
        notes = []
        for c in edge:
            now = next(x for x in after['cells'] if x['row'] == c['row'] and x['col'] == c['col'])
            if now['rowSpan'] == c['rowSpan']:
                notes.append(f"insert-row --below did not extend rowSpan of ({c['row']},{c['col']}) "
                             f"{c['rowSpan']}; merged with edit merge-cells")
                m = self.edit('merge-cells', '--table', op['table'], '--row', c['row'], '--col', c['col'],
                              '--end-row', br + 1, '--end-col', c['col'] + c['colSpan'] - 1)
                if m['rc'] != 0:
                    self.record(label, False, 'merge-cells: ' + m['err'], notes=notes)
                    return
        final = self.tables('verify')['tables'][op['table']]
        ok = final['rows'] == before['rows'] + 1 and all(
            next(x for x in final['cells'] if x['row'] == c['row'] and x['col'] == c['col'])['rowSpan']
            == c['rowSpan'] + 1 for c in edge)
        self.record(label, ok, '' if ok else 'row count or merge span wrong', notes=notes,
                    rows_before=before['rows'], rows_after=final['rows'])

    def finish(self, output_name):
        dst = os.path.join(OUT, output_name)
        shutil.copyfile(self.cur, dst)
        return dst

    def summary(self, output_name):
        done = sum(1 for o in self.ops if o['ok'])
        return {'output': f'outputs/rhwp/{output_name}', 'edit_secs': round(self.edit_secs, 3),
                'lookup_secs': {k: round(v, 3) for k, v in self.lookup_secs.items()},
                'seconds': round(self.edit_secs + self.lookup_secs['address'] + self.lookup_secs['read'], 3),
                'calls': self.calls,
                'ops_total': len(self.ops), 'ops_done': done, 'ops': self.ops}


def run_ops(key, doc, ops):
    for op in ops:
        kind = op['op']
        if kind == 'set_cell':
            doc.set_cell(op)
        elif kind == 'replace_in_cell':
            doc.replace_in_cell(op)
        elif kind == 'replace_all':
            doc.replace_all(op)
        elif kind == 'insert_row':
            doc.insert_row(op)
        else:
            doc.record(kind, False, 'not handled by driver')


def do_doc(key):
    t = TASKS[key]
    ext = os.path.splitext(t['input'])[1]
    doc = Doc(key, t['input'], ext)
    if key == 'E':
        r = doc.lookup('export-text', doc.cur, '--json', purpose='read')
        text = ''
        if isinstance(r['out'], dict):
            text = '\n'.join(p.get('text', '') for p in r['out'].get('pages', []))
        doc.record('read_all_text', r['rc'] == 0 and bool(text), r['err'],
                   secs=round(r['secs'], 3), chars=len(text), chars_no_ws=len(''.join(text.split())),
                   pages=r['out'].get('pageCount') if isinstance(r['out'], dict) else None)
        run_ops(key, doc, t['ops'][1:])
    else:
        run_ops(key, doc, t['ops'])
    out_name = t['output']
    doc.finish(out_name)
    doc.optional = []
    for op in t.get('optional', []):
        if op['op'] == 'insert_image':
            # rhwp only offers a page-anchored floating picture (seal/signature use).
            # Put it into a separate file so A.hwp stays a clean form fill.
            # Page 1 (0-based), inside the visible part of the '사용결과' cell in
            # rhwp's own layout (cell x 247.8-694.8 px; 1 px = 75 HWPUNIT).
            dst = os.path.join(OUT, 'A_image_float.hwp')
            r = rhwp('edit', 'insert-image', doc.cur, '--image', os.path.join(ROOT, op['file']),
                     '--page', 1, '--x', 26000, '--y', 72000, '--width', 14000, '-o', dst, '--json')
            doc.optional.append({'op': 'insert_image (optional)', 'ok': False, 'partial': r['rc'] == 0,
                                 'secs': round(r['secs'], 3), 'output': 'outputs/rhwp/A_image_float.hwp',
                                 'envelope': r['out'] if isinstance(r['out'], dict) else str(r['out'])[:300],
                                 'why': 'edit insert-image only places a floating picture at page coordinates '
                                        '(anchored to the body paragraph holding the table, ctrl 1), not inline at '
                                        'the end of the cell; placed by hand-picked page coords into a separate file'
                                        + ('' if r['rc'] == 0 else ': ' + r['err'])})
    return doc


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    keys = sys.argv[1:] or ['A', 'B', 'C', 'D1', 'D2', 'E']
    res_path = os.path.join(WORK, 'cli_results.json')
    results = json.load(open(res_path, encoding='utf-8')) if os.path.exists(res_path) else {}
    for k in keys:
        d = do_doc(k)
        results[k] = d.summary(TASKS[k]['output'])
        if getattr(d, 'optional', None):
            results[k]['optional'] = d.optional
        s = results[k]
        print(f"{k}: {s['ops_done']}/{s['ops_total']} ops, seconds {s['seconds']} (edit {s['edit_secs']}, lookups {s['lookup_secs']}) calls {s['calls']}")
        for o in s['ops']:
            if not o['ok']:
                print('   FAIL', o['op'], '|', o['why'][:300])
        json.dump(results, open(res_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
