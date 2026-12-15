import {spawn} from 'node:child_process';
const p=spawn('node',['<BENCH>/tools/extras/hwpx-mcp/mcp-server/dist/index.js'],{stdio:['pipe','pipe','ignore']});
let b='';p.stdout.on('data',d=>{b+=d;let i;while((i=b.indexOf('\n'))>=0){const l=b.slice(0,i);b=b.slice(i+1);try{const m=JSON.parse(l);if(m.id===2){for(const t of m.result.tools)if(process.argv.slice(2).includes(t.name))console.log(t.name,t.description.slice(0,600),JSON.stringify(t.inputSchema.properties),'req',t.inputSchema.required);p.kill();process.exit()}}catch{}}});
p.stdin.write(JSON.stringify({jsonrpc:'2.0',id:1,method:'initialize',params:{protocolVersion:'2024-11-05',capabilities:{},clientInfo:{name:'b',version:'0'}}})+'\n');
p.stdin.write(JSON.stringify({jsonrpc:'2.0',method:'notifications/initialized'})+'\n');
p.stdin.write(JSON.stringify({jsonrpc:'2.0',id:2,method:'tools/list',params:{}})+'\n');
