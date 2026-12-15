"""Redo document C with `set-cell --keep-style` for the four table-100 cells only
(r0c1, r0c3, r1c1, r2c1); the other 18 operations run exactly as in bench_cli.py.
Output: outputs/rhwp/C_keepstyle.hwpx, results in tools/rhwp/work/c_keepstyle_results.json.
usage: python -I bench_c_keepstyle.py"""
import copy
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bench_cli as B  # noqa: E402

KEEP = {(0, 1), (0, 3), (1, 1), (2, 1)}


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    t = copy.deepcopy(B.TASKS['C'])
    for op in t['ops']:
        if op['op'] == 'set_cell' and op['table'] == 100 and not op['nested'] and (op['row'], op['col']) in KEEP:
            op['keep_style'] = True
    doc = B.Doc('Ck', t['input'], '.hwpx')
    B.run_ops('C', doc, t['ops'])
    doc.finish('C_keepstyle.hwpx')
    s = doc.summary('C_keepstyle.hwpx')
    json.dump(s, open(os.path.join(B.WORK, 'c_keepstyle_results.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print(f"C_keepstyle: {s['ops_done']}/{s['ops_total']} ops, seconds {s['seconds']} (edit {s['edit_secs']})")
    for o in s['ops']:
        if not o['ok'] or 'keep-style' in o['op']:
            print('  ', o['ok'], o['op'][:80], o['why'][:200])


if __name__ == '__main__':
    main()
