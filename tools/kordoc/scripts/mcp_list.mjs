// List kordoc MCP tools and save the full schema.
import { McpClient } from './mcp_client.mjs';
import { writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { OUT } from './run.mjs';

const c = new McpClient();
const init = await c.init();
const list = await c.request('tools/list', {});
const tools = list.result?.tools ?? [];
writeFileSync(join(OUT, 'mcp_tools.json'), JSON.stringify({ serverInfo: init.result?.serverInfo, count: tools.length, tools }, null, 2));
console.log('server', JSON.stringify(init.result?.serverInfo), 'tools', tools.length);
for (const t of tools) console.log('-', t.name, '|', (t.description || '').replace(/\s+/g, ' ').slice(0, 160));
c.close();
