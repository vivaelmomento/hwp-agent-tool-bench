// Minimal stdio JSON-RPC client for the kordoc MCP server (kordoc-mcp = dist/mcp.js).
// Not registered in any Claude config; spawned directly.
import { spawn } from 'node:child_process';
import { join } from 'node:path';
import { TOOL, ENV, WORK } from './run.mjs';

export class McpClient {
  constructor() {
    this.proc = spawn(process.execPath, [join(TOOL, 'node_modules', 'kordoc', 'dist', 'mcp.js')], {
      env: ENV, cwd: WORK, stdio: ['pipe', 'pipe', 'pipe'],
    });
    this.buf = '';
    this.pending = new Map();
    this.nextId = 1;
    this.stderr = '';
    this.proc.stdout.setEncoding('utf8');
    this.proc.stdout.on('data', (d) => {
      this.buf += d;
      let i;
      while ((i = this.buf.indexOf('\n')) >= 0) {
        const line = this.buf.slice(0, i).trim();
        this.buf = this.buf.slice(i + 1);
        if (!line) continue;
        let msg;
        try { msg = JSON.parse(line); } catch { continue; }
        if (msg.id != null && this.pending.has(msg.id)) {
          this.pending.get(msg.id)(msg);
          this.pending.delete(msg.id);
        }
      }
    });
    this.proc.stderr.setEncoding('utf8');
    this.proc.stderr.on('data', (d) => { this.stderr += d; });
  }
  request(method, params) {
    const id = this.nextId++;
    const p = new Promise((res) => this.pending.set(id, res));
    this.proc.stdin.write(JSON.stringify({ jsonrpc: '2.0', id, method, params }) + '\n');
    return p;
  }
  notify(method, params) {
    this.proc.stdin.write(JSON.stringify({ jsonrpc: '2.0', method, params }) + '\n');
  }
  async init() {
    const r = await this.request('initialize', {
      protocolVersion: '2025-06-18', capabilities: {}, clientInfo: { name: 'bench-client', version: '0.0.1' },
    });
    this.notify('notifications/initialized', {});
    return r;
  }
  async call(name, args) {
    const t0 = process.hrtime.bigint();
    const r = await this.request('tools/call', { name, arguments: args });
    const seconds = Number(process.hrtime.bigint() - t0) / 1e9;
    return { seconds: +seconds.toFixed(3), ...r };
  }
  close() { this.proc.stdin.end(); this.proc.kill(); }
}
