// Probe the shape of MCP responses (parse_document, fill_form dry output).
import { McpClient } from './mcp_client.mjs';
import { join } from 'node:path';
import { WORK } from './run.mjs';

const c = new McpClient();
await c.init();
const r = await c.call('parse_document', { file_path: join(WORK, 'A_form.hwp'), keep_layout_tables: true });
console.log('seconds', r.seconds, 'isError', r.result?.isError);
for (const part of r.result?.content ?? []) console.log('---', part.type, JSON.stringify(part.text).slice(0, 1200));
const t = await c.call('parse_table', { file_path: join(WORK, 'B_blank.hwp'), table_index: 0 });
console.log('parse_table', t.seconds, JSON.stringify(t.result?.content?.[0]?.text).slice(0, 600));
const f = await c.call('parse_form', { file_path: join(WORK, 'A_form.hwp') });
console.log('parse_form', f.seconds, JSON.stringify(f.result?.content?.[0]?.text).slice(0, 600));
c.close();
