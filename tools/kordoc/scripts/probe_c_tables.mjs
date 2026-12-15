// Probe: map dump table indices (inputs/dump) to kordoc Markdown table ordinals for C (by label text).
import { kordoc, WORK, BENCH } from './run.mjs';
import { allTables, cellAt, resolveTable } from './mdtable.mjs';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

const src = join(WORK, 'C_rfp.hwpx');
const mdPath = join(WORK, 'C_rfp.layout.md');
const r = kordoc([src, '--keep-layout-tables', '--silent', '-o', mdPath]);
console.log('parse', r.status, r.seconds);
const md = readFileSync(mdPath, 'utf8');
const tabs = allTables(md);
console.log('md tables (layout kept):', tabs.length);
const dump = JSON.parse(readFileSync(join(BENCH, 'inputs', 'dump', 'C_rfp.tables.json'), 'utf8'));
console.log('dump tables:', dump.tableCount ?? dump.tables.length);
const want = { 68: [2, 0], 100: [0, 0], 102: [0, 0], 104: [5, 0], 113: [0, 0] };
for (const [ti, [rr, cc]] of Object.entries(want)) {
  const t = dump.tables.find((x) => x.index === +ti);
  const cell = t.cells.find((c) => c.row === rr && c.col === cc);
  console.log(`dump#${ti} ${t.rows}x${t.cols} r${rr}c${cc}:`, JSON.stringify(cell?.text?.slice(0, 60)));
  const probe = (cell?.text || '').replace(/\s+/g, ' ').trim().slice(0, 12);
  tabs.forEach((tb, i) => {
    const s = md.slice(tb.start, tb.end).replace(/\s+/g, ' ');
    if (probe && s.includes(probe)) console.log(`   -> md#${i} contains ${JSON.stringify(probe)}; head=${JSON.stringify(s.slice(0, 140))}`);
  });
}
