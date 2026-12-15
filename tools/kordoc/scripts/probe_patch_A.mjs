// Probe: can `kordoc patch` write HWP 5.x in place (no @rhwp/core)?
import { kordoc, WORK } from './run.mjs';
import { setCell } from './mdtable.mjs';
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const fields = JSON.parse(readFileSync(join(WORK, '..', 'scripts', 'A_fill_fields.json'), 'utf8'));
const variant = process.argv[2] || 'short'; // short: single-paragraph values only
const src = join(WORK, 'A_form.hwp');
const mdPath = join(WORK, 'A_probe.src.md');
let r = kordoc([src, '--keep-layout-tables', '--silent', '-o', mdPath]);
let md = readFileSync(mdPath, 'utf8');
md = setCell(md, 0, [], 1, 1, fields['기업명']);
md = setCell(md, 0, [], 1, 3, fields['대표자'][0]);
md = setCell(md, 1, [], 0, 1, fields['대표자'][1]);
if (variant === 'long') md = setCell(md, 0, [], 5, 1, fields['사용결과']);
const ed = join(WORK, `A_probe.${variant}.md`);
writeFileSync(ed, md);
r = kordoc(['patch', src, ed, '-o', join(WORK, `A_probe.${variant}.hwp`), '--json']);
console.log(r.status, r.seconds, r.stdout.slice(0, 3000), r.stderr.slice(0, 2000));
