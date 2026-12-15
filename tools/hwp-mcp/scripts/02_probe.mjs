// Ad-hoc probe: call one tool with JSON args and print the result.
// usage: node 02_probe.mjs <profile> <tool> '<json args>'
import { startServer } from "./rpc.mjs";
const [profile, tool, argsJson] = process.argv.slice(2);
const srv = await startServer({ profile, extraEnv: { PATH: `C:\\Windows\\System32;${process.env.PATH}` } });
await srv.waitEngine();
const r = await srv.call(tool, argsJson ? JSON.parse(argsJson) : {});
console.log(JSON.stringify({ seconds: r.seconds, isError: r.isError }));
console.log(r.text);
await srv.close();
