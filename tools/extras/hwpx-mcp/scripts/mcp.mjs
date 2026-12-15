// minimal stdio JSON-RPC client: node mcp.mjs <script.json>  (array of {name,args})
import {spawn} from 'node:child_process';
import fs from 'node:fs';
const calls = JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const p = spawn('node',['<BENCH>/tools/extras/hwpx-mcp/mcp-server/dist/index.js'],{stdio:['pipe','pipe','inherit']});
let buf='';const pend=new Map();let id=1;
p.stdout.on('data',d=>{buf+=d;let i;while((i=buf.indexOf('\n'))>=0){const l=buf.slice(0,i);buf=buf.slice(i+1);if(!l.trim())continue;try{const m=JSON.parse(l);if(m.id&&pend.has(m.id)){pend.get(m.id)(m);pend.delete(m.id)}}catch(e){}}});
const rpc=(method,params)=>new Promise(r=>{const i=id++;pend.set(i,r);p.stdin.write(JSON.stringify({jsonrpc:'2.0',id:i,method,params})+'\n')});
await rpc('initialize',{protocolVersion:'2024-11-05',capabilities:{},clientInfo:{name:'bench',version:'0'}});
p.stdin.write(JSON.stringify({jsonrpc:'2.0',method:'notifications/initialized'})+'\n');
if(process.argv[3]==='list'){const r=await rpc('tools/list',{});console.log(r.result.tools.map(t=>t.name+': '+(t.description||'').slice(0,90)).join('\n'));p.kill();process.exit(0)}
for(const c of calls){const t=Date.now();const r=await rpc('tools/call',{name:c.name,arguments:c.args});const txt=JSON.stringify(r.result??r.error);console.log(`## ${c.name} ${JSON.stringify(c.args).slice(0,160)} (${Date.now()-t}ms)\n${txt.slice(0,+process.env.MAXOUT||700)}`)}
p.kill();
