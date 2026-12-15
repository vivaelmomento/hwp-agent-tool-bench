"""Re-check three issues from the October rhwp benchmark, using rhwp only.

(1) split-paragraph: does it rewrite the stored line breaks (LINE_SEG) of the
    preceding paragraph / first half?  -> outputs/rhwp/regress_split.hwp
(2) insert-paragraph: does the new paragraph keep the hanging indent?
    -> outputs/rhwp/regress_insertpara.hwp
(3) page counts reported by rhwp (info / explain / dump-pages, compat 2022 and
    2024) versus Hancom counts given by the lead.

Inspection uses `rhwp dump` (text) and `rhwp dump-pages --json`.
usage: python -I bench_regress.py
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
RHWP = os.path.join(ROOT, 'tools', 'rhwp-cli', 'rhwp', 'rhwp.exe')
WORK = os.path.join(ROOT, 'tools', 'rhwp', 'work')
OUT = os.path.join(ROOT, 'outputs', 'rhwp')
ENV = dict(os.environ, RHWP_WEBFONT_OFFLINE='1')
HANCOM = {'A_form.hwp': 1, 'B_blank.hwp': 1, 'C_rfp.hwpx': 103, 'D1_summary.hwp': 1,
          'D2_career.hwp': 2, 'E_plan.hwp': 10}


def run(*args):
    t0 = time.perf_counter()
    p = subprocess.run([RHWP, *map(str, args)], capture_output=True, env=ENV, cwd=WORK)
    return (p.returncode, p.stdout.decode('utf-8', 'replace'), p.stderr.decode('utf-8', 'replace'),
            round(time.perf_counter() - t0, 3))


def paras(path):
    """Parse `rhwp dump` body paragraphs of section 0 -> {idx: {ps, indent, text, ls:[(ts,vpos,lh,sw)]}}."""
    rc, out, err, _ = run('dump', path, '--section', '0')
    res, cur = {}, None
    for line in out.splitlines():
        m = re.match(r'--- 문단 0\.(\d+) ---', line)
        if m:
            cur = res.setdefault(int(m.group(1)), {'ls': [], 'text': '', 'ps': None, 'indent': None, 'left': None})
            continue
        if cur is None:
            continue
        if line.startswith('  텍스트:'):
            cur['text'] = line.split(':', 1)[1].strip()[:40]
        m = re.match(r'\s+\[PS\] ps_id=(\d+)', line)
        if m:
            cur['ps'] = int(m.group(1))
        m = re.match(r'\s+margins: left=(-?\d+) right=-?\d+ indent=(-?\d+)', line)
        if m and cur['indent'] is None:
            cur['left'], cur['indent'] = int(m.group(1)), int(m.group(2))
        m = re.match(r'\s+ls\[\d+\]: ts=(\d+), vpos=(-?\d+), lh=(\d+), .*sw=(\d+)', line)
        if m:
            cur['ls'].append(tuple(int(x) for x in m.groups()))
    return res


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    rep = {}
    src = os.path.join(WORK, 'E_reg_in.hwp')
    shutil.copyfile(os.path.join(ROOT, 'inputs', 'E_plan.hwp'), src)
    before = paras(src)

    # ---------- (1) split paragraph 0.14 (3 stored lines: ts 0/47/91) at offset 70 ----------
    target, offset = 14, 70
    out1 = os.path.join(OUT, 'regress_split.hwp')
    rc, so, se, secs = run('edit', 'split-paragraph', src, '--section', 0, '--para', target,
                           '--offset', offset, '-o', out1, '--json')
    after = paras(out1)
    r1 = {'cmd': f'rhwp edit split-paragraph E_plan.hwp --section 0 --para {target} --offset {offset}',
          'rc': rc, 'secs': secs, 'envelope': so.strip()[:400], 'stderr': se.strip()[:300]}
    cmp = {}
    for i in (target - 2, target - 1):
        cmp[f'0.{i} (before split target)'] = {'ls_before': before[i]['ls'], 'ls_after': after[i]['ls'],
                                              'unchanged': before[i]['ls'] == after[i]['ls']}
    cmp[f'0.{target} first half'] = {'ls_before': before[target]['ls'], 'ls_after': after[target]['ls'],
                                    'text_after': after[target]['text']}
    cmp[f'0.{target + 1} second half (new)'] = {'ls_after': after[target + 1]['ls'], 'ps': after[target + 1]['ps'],
                                               'indent': after[target + 1]['indent'],
                                               'text_after': after[target + 1]['text']}
    # paragraphs further down: are stored segments shifted only in vpos?
    later = []
    for i in range(target + 1, target + 6):
        b, a = before[i], after[i + 1]
        later.append({'para': f'0.{i}->0.{i + 1}', 'ts_same': [x[0] for x in b['ls']] == [x[0] for x in a['ls']],
                      'vpos_delta': (a['ls'][0][1] - b['ls'][0][1]) if a['ls'] and b['ls'] else None})
    cmp['following paragraphs'] = later
    r1['compare'] = cmp
    rep['split_paragraph'] = r1

    # ---------- (2) insert paragraph after 0.14 (ps 53, hanging indent -2000) + text ----------
    out2 = os.path.join(OUT, 'regress_insertpara.hwp')
    tmp = os.path.join(WORK, 'E_reg_ins1.hwp')
    rc, so, se, secs = run('edit', 'insert-paragraph', src, '--section', 0, '--para', target + 1,
                           '-o', tmp, '--json')
    r2 = {'cmd': f'rhwp edit insert-paragraph E_plan.hwp --section 0 --para {target + 1}', 'rc': rc, 'secs': secs,
          'envelope': so.strip()[:400], 'stderr': se.strip()[:300]}
    text = ('• 시험 문단: 내어쓰기가 유지되는지 보려고 두 줄 이상이 되도록 길게 쓴 문장이며, '
            '둘째 줄이 글머리표 뒤에서 시작하면 내어쓰기가 살아 있는 것이다.')
    rc2, so2, se2, secs2 = run('edit', 'insert-text', tmp, '--section', 0, '--para', target + 1,
                               '--offset', 0, '--text', text, '-o', out2, '--json')
    r2['insert_text'] = {'rc': rc2, 'secs': secs2, 'envelope': so2.strip()[:300], 'stderr': se2.strip()[:300]}
    a1 = paras(tmp)
    a2 = paras(out2)
    r2['compare'] = {
        'source_para_0.14': {k: before[target][k] for k in ('ps', 'left', 'indent')},
        'new_empty_para_0.15': {k: a1[target + 1][k] for k in ('ps', 'left', 'indent', 'ls')},
        'new_para_with_text_0.15': {k: a2[target + 1][k] for k in ('ps', 'left', 'indent', 'ls', 'text')},
        'old_0.15_now_0.16': {'ps_before': before[target + 1]['ps'], 'ps_after': a2[target + 2]['ps'],
                              'indent_after': a2[target + 2]['indent']},
        'para_0.14_unchanged': before[target]['ls'] == a2[target]['ls'] and before[target]['ps'] == a2[target]['ps'],
    }
    rep['insert_paragraph'] = r2

    # ---------- (3) page counts ----------
    pages = {}
    for name, hancom in HANCOM.items():
        p = os.path.join(ROOT, 'inputs', name)
        row = {'hancom': hancom}
        rc, so, se, secs = run('info', p, '--json')
        try:
            row['info'] = json.loads(so).get('pageCount')
        except json.JSONDecodeError:
            row['info'] = None
        rc, so, se, secs = run('explain', p, '--json')
        try:
            row['explain'] = json.loads(so).get('pageCount')
        except json.JSONDecodeError:
            row['explain'] = None
        for compat in ('2022', '2024'):
            rc, so, se, secs = run('dump-pages', p, '--json', '--compat', compat)
            try:
                row[f'dump_pages_{compat}'] = json.loads(so).get('pageCount')
            except json.JSONDecodeError:
                row[f'dump_pages_{compat}'] = None
            row[f'dump_pages_{compat}_secs'] = secs
            warn = [l for l in se.splitlines() if l.strip()]
            if warn:
                row[f'dump_pages_{compat}_stderr'] = warn[:3]
        row['matches_hancom'] = row.get('dump_pages_2022') == hancom
        pages[name] = row
    rep['page_counts'] = pages
    json.dump(rep, open(os.path.join(WORK, 'regress_results.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
