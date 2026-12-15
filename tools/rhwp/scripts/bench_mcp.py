"""Repeat document A through `rhwp mcp-serve` (stdio JSON-RPC) and probe MCP limits.

Writes outputs/rhwp/A_mcp.hwp and tools/rhwp/work/mcp_results.json.
usage: python -I bench_mcp.py
"""
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mcp_client import MCP, ROOT, WORK  # noqa: E402

OUT = os.path.join(ROOT, 'outputs', 'rhwp')
TASKS = json.load(open(os.path.join(ROOT, 'tasks', 'tasks.json'), encoding='utf-8'))


def payload(resp):
    """Return (is_error, parsed_or_text) from a tools/call response."""
    if 'error' in resp:
        return True, resp['error']
    res = resp['result']
    texts = [c.get('text', '') for c in res.get('content', []) if c.get('type') == 'text']
    body = res.get('structuredContent')
    if body is None:
        joined = '\n'.join(texts)
        try:
            body = json.loads(joined)
        except (json.JSONDecodeError, ValueError):
            body = joined
    return bool(res.get('isError')), body


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    log = os.path.join(WORK, 'mcp_log.jsonl')
    if os.path.exists(log):
        os.remove(log)
    m = MCP(log_path=log)
    t_start = time.perf_counter()
    m.init()
    tl, tl_secs = m.send('tools/list', {})
    n_tools = len(tl['result']['tools'])
    results = {'tools_count': n_tools, 'tools_list_secs': round(tl_secs, 3), 'calls': [], 'ops': []}
    tool_secs = 0.0

    def call(name, args, note=''):
        nonlocal tool_secs
        resp, secs = m.call(name, args)
        tool_secs += secs
        err, body = payload(resp)
        results['calls'].append({'tool': name, 'secs': round(secs, 3), 'error': err, 'note': note,
                                 'body': (json.dumps(body, ensure_ascii=False) if not isinstance(body, str) else body)[:400]})
        return err, body

    src = os.path.join(WORK, 'A_mcp_00.hwp')
    shutil.copyfile(os.path.join(ROOT, TASKS['A']['input']), src)
    ops = TASKS['A']['ops']

    # ---- 1. session: hwp_open + hwp_doc_set_cell + hwp_doc_save ----
    err, body = call('hwp_open', {'path': src})
    doc_id = body.get('docId') if isinstance(body, dict) else None
    multi = None
    for op in ops:
        lines = op['value'].split('\n')
        if len(lines) > 1:
            # probe: does the session tool accept a newline value?
            e, b = call('hwp_doc_set_cell', {'docId': doc_id, 'table': op['table'], 'row': op['row'],
                                             'col': op['col'], 'text': op['value']}, note='probe multi-line value')
            results['multiline_probe'] = {'error': e, 'body': b if isinstance(b, str) else json.dumps(b, ensure_ascii=False)[:300]}
            multi = op
            text = lines[0]
        else:
            text = op['value']
        e, b = call('hwp_doc_set_cell', {'docId': doc_id, 'table': op['table'], 'row': op['row'],
                                         'col': op['col'], 'text': text})
        results['ops'].append({'op': f"hwp_doc_set_cell t{op['table']} ({op['row']},{op['col']})", 'ok': not e,
                               'why': '' if not e else str(b)[:300]})
    s1 = os.path.join(WORK, 'A_mcp_01.hwp')
    e, b = call('hwp_doc_save', {'docId': doc_id, 'output': s1, 'verify': True})
    results['session_save'] = {'error': e, 'body': b if isinstance(b, str) else json.dumps(b, ensure_ascii=False)[:300]}
    call('hwp_close', {'docId': doc_id})

    # ---- 2. stateless chain for the multi-paragraph cell (no session tool exists) ----
    cur, n = s1, 1

    def step(name, args):
        nonlocal cur, n
        n += 1
        out = os.path.join(WORK, f'A_mcp_{n:02d}.hwp')
        e, b = call(name, {'path': cur, 'output': out, **args})
        if not e and os.path.exists(out):
            cur = out
        return e, b

    ok = True
    why = ''
    if multi:
        t, r, c = multi['table'], multi['row'], multi['col']
        lines = multi['value'].split('\n')
        merged = 0
        for _ in range(60):
            e, b = step('hwp_merge_paragraph_in_cell', {'table': t, 'row': r, 'col': c, 'cellPara': 1})
            if e:
                break
            merged += 1
        for i in range(1, len(lines)):
            e, b = step('hwp_split_paragraph_in_cell', {'table': t, 'row': r, 'col': c,
                                                        'cellPara': i - 1, 'offset': len(lines[i - 1])})
            if e:
                ok, why = False, f'split {i}: {b}'
                break
            if lines[i]:
                e, b = step('hwp_insert_text_in_cell', {'table': t, 'row': r, 'col': c,
                                                        'cellPara': i, 'offset': 0, 'text': lines[i]})
                if e:
                    ok, why = False, f'insert {i}: {b}'
                    break
        results['ops'].append({'op': f'multi-paragraph cell t{t} ({r},{c}) via stateless split/insert',
                               'ok': ok, 'why': why, 'leftover_paragraphs_merged': merged})
    final = os.path.join(OUT, 'A_mcp.hwp')
    shutil.copyfile(cur, final)
    results['tool_secs_A'] = round(tool_secs, 3)

    # ---- 3. read back + compare with CLI output ----
    e, b = call('hwp_export_tables', {'path': final}, note='verify')
    cli_e, cli_b = call('hwp_export_tables', {'path': os.path.join(OUT, 'A.hwp')}, note='verify')
    diffs = []
    if isinstance(b, dict) and isinstance(cli_b, dict):
        for ti, (ta, tb) in enumerate(zip(b['tables'], cli_b['tables'])):
            for ca, cb in zip(ta['cells'], tb['cells']):
                if ca['text'] != cb['text']:
                    diffs.append([ti, ca['row'], ca['col']])
        for op in ops:
            got = next(x['text'] for x in b['tables'][op['table']]['cells']
                       if x['row'] == op['row'] and x['col'] == op['col'])
            if got != op['value']:
                diffs.append(['value-mismatch', op['table'], op['row'], op['col']])
    results['readback_cell_diffs_vs_cli'] = diffs
    e, b = call('hwp_ir_diff', {'a': os.path.join(OUT, 'A.hwp'), 'b': final}, note='verify')
    results['ir_diff_vs_cli'] = b if isinstance(b, str) else json.dumps(b, ensure_ascii=False)[:600]

    # ---- 4. probes: nested table address and occurrence-scoped replace ----
    bsrc = os.path.join(WORK, 'B_mcp_probe_in.hwp')
    shutil.copyfile(os.path.join(ROOT, TASKS['B']['input']), bsrc)
    e, b = call('hwp_set_cell', {'path': bsrc, 'table': '0/0,0/0', 'row': 0, 'col': 2, 'text': 'x',
                                 'dryRun': True}, note='probe nested address string')
    results['probe_nested_string'] = {'error': e, 'body': b if isinstance(b, str) else json.dumps(b, ensure_ascii=False)[:300]}
    e, b = call('hwp_replace_text', {'path': bsrc, 'find': '(    )', 'replace': '( O )', 'occurrence': 0,
                                     'dryRun': True}, note='probe occurrence arg')
    results['probe_replace_occurrence'] = {'error': e, 'body': b if isinstance(b, str) else json.dumps(b, ensure_ascii=False)[:300]}
    e, b = call('hwp_run_plan', {'plan': {'planVersion': '1.0', 'input': bsrc,
                                          'output': os.path.join(WORK, 'B_mcp_probe_plan.hwp'), 'dryRun': True,
                                          'steps': [{'action': 'set_cell', 'table': '0/0,0/0', 'row': 0, 'col': 2,
                                                     'text': 'x'}]}}, note='probe plan nested')
    results['probe_plan_nested'] = {'error': e, 'body': b if isinstance(b, str) else json.dumps(b, ensure_ascii=False)[:300]}

    m.close()
    results['wall_secs_total'] = round(time.perf_counter() - t_start, 3)
    results['server_stderr_tail'] = ''.join(m.stderr[-5:])[:500]
    json.dump(results, open(os.path.join(WORK, 'mcp_results.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in results.items() if k != 'calls'}, ensure_ascii=False, indent=1))
    print('calls:', len(results['calls']))


if __name__ == '__main__':
    main()
