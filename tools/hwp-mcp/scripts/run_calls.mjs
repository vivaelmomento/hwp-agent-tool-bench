// Run a list of MCP tool calls from a JSON file on one hwp-mcp server session.
// usage: node run_calls.mjs <calls.json> [profile=full] [log.json]
// calls.json: [{ "id": "A-op1", "tool": "hwp_set_cell", "args": {...} }, ...]
// "$W" in any string arg is replaced with the absolute work dir, "$O" with outputs/hwp-mcp,
// "$I" with inputs/, "$T" with tasks/.
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { startServer, TOOL_ROOT, BENCH_ROOT } from "./rpc.mjs";

const [callsPath, profile = "full", logPath] = process.argv.slice(2);
const fwd = (p) => p.replace(/\\/g, "/");
const subs = {
  $W: fwd(resolve(TOOL_ROOT, "work")),
  $O: fwd(resolve(BENCH_ROOT, "outputs", "hwp-mcp")),
  $I: fwd(resolve(BENCH_ROOT, "inputs")),
  $T: fwd(resolve(BENCH_ROOT, "tasks")),
};
const expand = (v) => {
  if (typeof v === "string") return v.replace(/\$[WOIT]/g, (m) => subs[m]);
  if (Array.isArray(v)) return v.map(expand);
  if (v && typeof v === "object") return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, expand(x)]));
  return v;
};

const calls = JSON.parse(readFileSync(callsPath, "utf8"));
const srv = await startServer({ profile, extraEnv: { PATH: `C:\\Windows\\System32;${process.env.PATH}` } });
await srv.waitEngine();
const results = [];
for (const c of calls) {
  const r = await srv.call(c.tool, expand(c.args));
  results.push({ id: c.id, tool: c.tool, args: expand(c.args), seconds: +r.seconds.toFixed(4), isError: r.isError, text: r.text });
  const short = r.text.length > (c.full ? 100000 : 1200) ? r.text.slice(0, c.full ? 100000 : 1200) + " …[truncated]" : r.text;
  console.log(`### ${c.id} ${c.tool} ${r.seconds.toFixed(3)}s isError=${r.isError}\n${short}\n`);
}
await srv.close();
if (logPath) writeFileSync(logPath, JSON.stringify(results, null, 2));
