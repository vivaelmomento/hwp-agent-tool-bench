// Convert every input document to Markdown with the kordoc CLI and time it.
import { kordoc, WORK, OUT } from './run.mjs';
import { writeFileSync, readFileSync, existsSync, mkdirSync, statSync } from 'node:fs';
import { join } from 'node:path';

const docs = { A: 'A_form.hwp', B: 'B_blank.hwp', C: 'C_rfp.hwpx', D1: 'D1_summary.hwp', D2: 'D2_career.hwp', E: 'E_plan.hwp' };
const readDir = join(OUT, 'read');
mkdirSync(readDir, { recursive: true });
const results = {};
for (const [k, f] of Object.entries(docs)) {
  const out = join(readDir, f.replace(/\.(hwpx?|HWPX?)$/, '.md'));
  // Default markdown conversion; images extracted next to the md (kordoc default behaviour).
  const r = kordoc([join(WORK, f), '-o', out]);
  const md = existsSync(out) ? readFileSync(out, 'utf8') : '';
  // Plain text variant for character counts (no image placeholders / link syntax).
  const outPlain = join(readDir, f.replace(/\.(hwpx?)$/i, '.plain.md'));
  const rp = kordoc([join(WORK, f), '-o', outPlain, '--plain', '--no-images', '--silent']);
  const plain = existsSync(outPlain) ? readFileSync(outPlain, 'utf8') : '';
  results[k] = {
    input: f, md: out, status: r.status, seconds: r.seconds, md_chars: md.length,
    tables_html: (md.match(/<table/g) || []).length,
    plain_status: rp.status, plain_seconds: rp.seconds, plain_chars: plain.length,
    plain_chars_no_ws: plain.replace(/\s+/g, '').length,
    stderr: r.stderr.slice(0, 800),
  };
  console.log(k, JSON.stringify(results[k]));
}
writeFileSync(join(readDir, 'read_timings.json'), JSON.stringify(results, null, 2));
