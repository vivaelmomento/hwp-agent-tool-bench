// one-session runner: node call1.mjs <steps.json> ; steps may use "$doc" for doc id. prints full results to stdout
import {spawn} from 'node:child_process';import fs from 'node:fs';
const steps=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const p=spawn('node',['<BENCH>/tools/extras/hwpx-mcp/mcp-server/dist/index.js'],{stdio:['pipe','pipe','ignore']});
let b='';const pend=new Map();let id=1;
p.stdout.on('data',d=>{b+=d;let i;while((i=b.indexOf('\n'))>=0){const l=b.slice(0,i);b=b.slice(i+1);try{const m=JSON.parse(l);if(m.id&&pend.has(m.id)){pend.get(m.id)(m);pend.delete(m.id)}}catch{}}});
const rpc=(method,params)=>new Promise(r=>{const i=id++;pend.set(i,r);p.stdin.write(JSON.stringify({jsonrpc:'2.0',id:i,method,params})+'\n')});
await rpc('initialize',{protocolVersion:'2024-11-05',capabilities:{},clientInfo:{name:'b',version:'0'}});
p.stdin.write(JSON.stringify({jsonrpc:'2.0',method:'notifications/initialized'})+'\n');
let doc=null;const out=[];
for(const s of steps){const args=JSON.parse(JSON.stringify(s.args).replaceAll('$doc',doc));const t=Date.now();const r=await rpc('tools/call',{name:s.name,arguments:args});
 const txt=(r.result?.content?.map(c=>c.text).join('\n'))??JSON.stringify(r.error);
 if(s.name==='open_document'){const m=txt.match(/"?(?:doc_?[iI]d|id)"?\s*[:=]\s*"?([\w-]+)/);doc=m?m[1]:null}
 out.push({name:s.name,args,ms:Date.now()-t,isError:r.result?.isError,txt});}
fs.writeFileSync(process.argv[3],JSON.stringify(out,null,1));
console.log(out.map(o=>`## ${o.name} ${JSON.stringify(o.args).slice(0,200)} ${o.ms}ms err=${o.isError}\n${o.txt.slice(0,+process.env.MAXOUT||500)}`).join('\n'));
p.kill();
