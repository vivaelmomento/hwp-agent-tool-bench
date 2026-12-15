"""Minimal stdio JSON-RPC client for `rhwp mcp-serve` (newline-delimited JSON).

usage:
  python -I mcp_client.py list            -> writes work/mcp_tools.json, prints names
  (imported by bench_mcp.py for tools/call)
"""
import json
import os
import subprocess
import sys
import threading
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
RHWP = os.path.join(ROOT, 'tools', 'rhwp-cli', 'rhwp', 'rhwp.exe')
WORK = os.path.join(ROOT, 'tools', 'rhwp', 'work')
ENV = dict(os.environ, RHWP_WEBFONT_OFFLINE='1')


class MCP:
    def __init__(self, log_path=None):
        self.p = subprocess.Popen([RHWP, 'mcp-serve'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, env=ENV, cwd=WORK)
        self.id = 0
        self.stderr = []
        threading.Thread(target=self._drain, daemon=True).start()
        self.log = open(log_path, 'a', encoding='utf-8') if log_path else None

    def _drain(self):
        for line in self.p.stderr:
            self.stderr.append(line.decode('utf-8', 'replace'))

    def send(self, method, params=None, notify=False):
        msg = {'jsonrpc': '2.0', 'method': method}
        if params is not None:
            msg['params'] = params
        if not notify:
            self.id += 1
            msg['id'] = self.id
        data = (json.dumps(msg, ensure_ascii=False) + '\n').encode('utf-8')
        t0 = time.perf_counter()
        self.p.stdin.write(data)
        self.p.stdin.flush()
        if notify:
            return None, 0.0
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError('server closed: ' + ''.join(self.stderr[-5:]))
            resp = json.loads(line.decode('utf-8'))
            if resp.get('id') == msg['id']:
                secs = time.perf_counter() - t0
                if self.log:
                    self.log.write(json.dumps({'method': method, 'params': params, 'secs': round(secs, 3),
                                               'resp': json.dumps(resp, ensure_ascii=False)[:800]},
                                              ensure_ascii=False) + '\n')
                    self.log.flush()
                return resp, secs

    def init(self):
        r, _ = self.send('initialize', {'protocolVersion': '2025-06-18', 'capabilities': {},
                                        'clientInfo': {'name': 'bench-client', 'version': '0.1'}})
        self.send('notifications/initialized', notify=True)
        return r

    def call(self, name, args):
        return self.send('tools/call', {'name': name, 'arguments': args})

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=10)
        except Exception:
            self.p.kill()


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    m = MCP()
    init = m.init()
    print('server:', json.dumps(init.get('result', init), ensure_ascii=False)[:600])
    r, secs = m.send('tools/list', {})
    tools = r['result']['tools']
    json.dump(r['result'], open(os.path.join(WORK, 'mcp_tools.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    print(f'{len(tools)} tools ({secs:.3f}s)')
    for t in tools:
        props = list(t.get('inputSchema', {}).get('properties', {}).keys())
        print('-', t['name'], '|', (t.get('description') or '')[:110].replace('\n', ' '), '|', props)
    m.close()
