// Step 1: start the server (curated, then full), let it resolve/download the
// rhwp engine into tools/hwp-mcp/cache, and record tool counts + tool schemas.
import { writeFileSync, mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { startServer, TOOL_ROOT } from "./rpc.mjs";

const outDir = resolve(TOOL_ROOT, "logs");
mkdirSync(outDir, { recursive: true });
const extraEnv = process.argv[2] === "syspath"
  ? { PATH: `C:\\Windows\\System32;${process.env.PATH}` }
  : {};

const summary = {};
for (const profile of ["curated", "full"]) {
  const t0 = performance.now();
  const srv = await startServer({ profile, extraEnv, log: (s) => console.error(`[${profile}] ${s}`) });
  const before = await srv.listTools();
  const status = await srv.waitEngine();
  const after = await srv.listTools();
  const engineSeconds = (performance.now() - t0) / 1000;
  summary[profile] = {
    serverInfo: srv.init.result?.serverInfo,
    toolsBeforeEngine: before.length,
    toolsAfterEngine: after.length,
    engineStatus: status,
    engineReadySeconds: engineSeconds,
    listChangedNotifications: srv.notifications.filter((n) => n.method === "notifications/tools/list_changed").length,
    stderr: srv.stderrLines,
  };
  writeFileSync(resolve(outDir, `tools_${profile}.json`), JSON.stringify(after, null, 2));
  await srv.close();
}
writeFileSync(resolve(outDir, "engine_summary.json"), JSON.stringify(summary, null, 2));
console.log(JSON.stringify(summary, null, 2));
