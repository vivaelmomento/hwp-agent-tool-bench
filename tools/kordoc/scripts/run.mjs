// Shared runner: executes the kordoc CLI with safety env flags and records wall time.
// Usage (as module): import { kordoc } from './run.mjs'
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { appendFileSync } from 'node:fs';

const here = dirname(fileURLToPath(import.meta.url));
export const TOOL = join(here, '..');
export const BENCH = join(TOOL, '..', '..');
export const CLI = join(TOOL, 'node_modules', 'kordoc', 'dist', 'cli.js');
export const WORK = join(TOOL, 'work');
export const OUT = join(BENCH, 'outputs', 'kordoc');
const LOG = join(TOOL, 'scripts', 'run.log');

// KORDOC_NO_HANCOM=1: never drive Hangul (Hwp.exe) via COM.
// KORDOC_OFFLINE=1: block model downloads / webhooks.
export const ENV = { ...process.env, KORDOC_NO_HANCOM: '1', KORDOC_OFFLINE: '1' };

export function kordoc(args, opts = {}) {
  const t0 = process.hrtime.bigint();
  const r = spawnSync(process.execPath, [CLI, ...args], {
    env: ENV, encoding: 'utf8', maxBuffer: 512 * 1024 * 1024, cwd: opts.cwd ?? WORK,
    input: opts.input,
  });
  const seconds = Number(process.hrtime.bigint() - t0) / 1e9;
  const rec = { args, status: r.status, seconds: +seconds.toFixed(3), stderr: (r.stderr || '').slice(0, 4000) };
  appendFileSync(LOG, JSON.stringify({ t: new Date().toISOString(), ...rec }) + '\n');
  return { ...rec, stdout: r.stdout || '' };
}
