// Minimal stdio JSON-RPC client for the hwp-mcp MCP server (no dependencies).
// Spawns `node <src>/dist/server.js`, performs the MCP handshake, and exposes
// listTools / call / waitEngine / close. Every call records wall time.
import { spawn } from "node:child_process";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
export const TOOL_ROOT = resolve(HERE, "..");
export const BENCH_ROOT = resolve(TOOL_ROOT, "..", "..");
export const SERVER_JS = resolve(TOOL_ROOT, "src", "dist", "server.js");

export async function startServer({ profile = "curated", extraEnv = {}, log = () => {} } = {}) {
  const env = { ...process.env };
  // Do not hand any token/key variables to the tool.
  for (const k of Object.keys(env)) {
    if (/TOKEN|KEY|SECRET|PASSWORD|CREDENTIAL|GH_|GITHUB_|ANTHROPIC|OPENAI/i.test(k)) delete env[k];
  }
  env.HWP_MCP_PROFILE = profile;
  env.HWP_MCP_CACHE_DIR = resolve(TOOL_ROOT, "cache");
  Object.assign(env, extraEnv);

  const child = spawn(process.execPath, [SERVER_JS], { env, stdio: ["pipe", "pipe", "pipe"] });
  const stderrLines = [];
  child.stderr.setEncoding("utf8");
  child.stderr.on("data", (d) => {
    for (const line of d.split(/\r?\n/)) if (line.trim()) { stderrLines.push(line); log(`[stderr] ${line}`); }
  });

  let buf = "";
  let nextId = 1;
  const pending = new Map();
  const notifications = [];
  const notifWaiters = [];
  child.stdout.setEncoding("utf8");
  child.stdout.on("data", (d) => {
    buf += d;
    let idx;
    while ((idx = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, idx).trim();
      buf = buf.slice(idx + 1);
      if (!line) continue;
      let msg;
      try { msg = JSON.parse(line); } catch { log(`[bad json] ${line.slice(0, 200)}`); continue; }
      if (msg.id !== undefined && pending.has(msg.id)) {
        const { res } = pending.get(msg.id);
        pending.delete(msg.id);
        res(msg);
      } else if (msg.method) {
        notifications.push(msg);
        for (const w of notifWaiters.splice(0)) w(msg);
      }
    }
  });

  function request(method, params, timeoutMs = 600_000) {
    const id = nextId++;
    const payload = JSON.stringify({ jsonrpc: "2.0", id, method, params }) + "\n";
    return new Promise((res, rej) => {
      const t = setTimeout(() => { pending.delete(id); rej(new Error(`timeout ${method}`)); }, timeoutMs);
      pending.set(id, { res: (m) => { clearTimeout(t); res(m); } });
      child.stdin.write(payload);
    });
  }
  function notify(method, params) {
    child.stdin.write(JSON.stringify({ jsonrpc: "2.0", method, params }) + "\n");
  }

  const init = await request("initialize", {
    protocolVersion: "2025-06-18",
    capabilities: {},
    clientInfo: { name: "bench-client", version: "0.0.1" },
  });
  notify("notifications/initialized", {});

  async function listTools() {
    const r = await request("tools/list", {});
    return r.result?.tools ?? [];
  }

  async function call(name, args = {}) {
    const t0 = performance.now();
    const r = await request("tools/call", { name, arguments: args });
    const seconds = (performance.now() - t0) / 1000;
    const content = r.result?.content ?? [];
    const text = content.map((c) => (c.type === "text" ? c.text : `[${c.type}]`)).join("\n");
    const isError = !!(r.error || r.result?.isError);
    return { name, args, seconds, isError, text: r.error ? JSON.stringify(r.error) : text };
  }

  async function waitEngine(timeoutMs = 180_000) {
    const t0 = Date.now();
    while (Date.now() - t0 < timeoutMs) {
      const s = await call("hwp_engine_status", {});
      let st;
      try { st = JSON.parse(s.text); } catch { st = null; }
      if (st?.rhwp?.state === "ready" || st?.rhwp?.state === "failed") return st;
      await new Promise((r) => setTimeout(r, 500));
    }
    throw new Error("engine wait timeout");
  }

  async function close() {
    child.stdin.end();
    await new Promise((r) => { child.once("exit", r); setTimeout(() => { child.kill(); r(); }, 3000); });
  }

  return { init, listTools, call, waitEngine, close, notifications, stderrLines, child };
}
