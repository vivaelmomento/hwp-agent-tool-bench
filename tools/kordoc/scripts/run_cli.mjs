// Main CLI run: fill every document with kordoc only.
// Method (kordoc's documented round-trip edit API, `kordoc patch`):
//   1) kordoc <src> --keep-layout-tables [--keep-empty-cols] -o src.md      (tool reader)
//   2) edit the target cells in that Markdown (mdtable.mjs locates a cell by logical grid coords)
//   3) kordoc patch <src> edited.md -o outputs/kordoc/<out> --json          (tool writer, in place)
//   4) kordoc <out> ...  -> re-read and check every op on the re-read Markdown (self-check, tool reader only)
import { kordoc, WORK, OUT, BENCH } from './run.mjs';
import { allTables, resolveTable, cellAt, setCell, replaceInCell, getCell, parseTable } from './mdtable.mjs';
import { readFileSync, writeFileSync, existsSync, copyFileSync, rmSync } from 'node:fs';
import { join, basename } from 'node:path';

const tasks = JSON.parse(readFileSync(join(BENCH, 'tasks', 'tasks.json'), 'utf8'));
const only = process.argv[2] ? process.argv[2].split(',') : null;
// variant 'norow': skip insert_row and the ops after it (HWP in-place patch cannot add table rows).
// variant 'full' : all ops; output goes to work/, and kordoc's <out>.rewrite.hwpx is published as outputs/<key>.hwpx.
const variant = process.argv[3] || '';
const norm = (s) => s.replace(/<br>/g, '\n').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&')
  .replace(/\*\*/g, '').replace(/[ \t ]+/g, ' ').split('\n').map((l) => l.trim()).filter(Boolean).join('\n');

function tableOrdinalByText(md, text) {
  const tabs = allTables(md);
  const i = tabs.findIndex((t) => md.slice(t.start, t.end).replace(/\s+/g, ' ').includes(text));
  if (i < 0) throw new Error(`no md table containing ${JSON.stringify(text)}`);
  return i;
}

// Per document: how to map the task's dump table index to kordoc's Markdown table (by label text).
const DOCS = {
  A: { parse: [], tableText: { 1: '기업명', 2: '(서명 또는 인)' } },
  B: { parse: [], tableText: { 0: '수행실적증명서' } },
  C: { parse: ['--keep-empty-cols'], tableText: { 100: '회사설립년도', 102: '수행실적 총괄표(최근 3년)', 68: '개인정보 수집 동의서', 104: '제안사 참여조직 및 인력현황', 113: '입찰공고번호' } },
  D1: { parse: [], tableText: { 0: '신기술 기반 솔루션 도입' } },
  D2: { parse: [], tableText: { 0: '제공 서비스 인력 경력요약서' } },
  E: { parse: [], tableText: {} },
};

// Map plain text positions (markup ** removed) back to md offsets.
function plainIndexMap(md) {
  let plain = '', map = [];
  for (let i = 0; i < md.length; i++) {
    if (md.startsWith('**', i)) { i++; continue; }
    plain += md[i]; map.push(i);
  }
  return { plain, map };
}

function replaceAllMd(md, find, replace) {
  // exact occurrences first
  let n = md.split(find).length - 1;
  if (n > 0) return { md: md.split(find).join(replace), count: n, how: 'exact' };
  // markup-tolerant (kordoc renders bold as ** inside the sentence): only for append-style replacements
  if (!replace.startsWith(find)) return { md, count: 0, how: 'none' };
  const { plain, map } = plainIndexMap(md);
  const idx = [];
  for (let p = plain.indexOf(find); p >= 0; p = plain.indexOf(find, p + 1)) idx.push(p);
  const suffix = replace.slice(find.length);
  let out = md;
  for (const p of idx.reverse()) {
    const endMd = map[p + find.length - 1] + 1;
    out = out.slice(0, endMd) + suffix + out.slice(endMd);
  }
  return { md: out, count: idx.length, how: 'markup-tolerant (bold ** inside match)' };
}

function insertRowBelow(md, ord, belowRow) {
  const t = resolveTable(md, ord, []);
  const { rows } = parseTable(md, t);
  // locate the <tr> of belowRow
  const trRe = /<tr\b[^>]*>[\s\S]*?<\/tr>/g;
  trRe.lastIndex = t.start;
  let m, k = -1, hit = null;
  while ((m = trRe.exec(md)) && m.index < t.end) { k++; if (k === belowRow) { hit = m; break; } }
  if (!hit) throw new Error('row not found');
  const rowCells = rows[belowRow].length;
  const newRow = '\n<tr>' + '<td></td>'.repeat(rowCells) + '</tr>';
  let out = md.slice(0, hit.index + hit[0].length) + newRow + md.slice(hit.index + hit[0].length);
  // extend any rowspan cell that covers belowRow but ends there (left vertical merge)
  const { grid } = parseTable(out, resolveTable(out, ord, []));
  const spanning = grid.filter((c) => c.rs > 1 && c.row <= belowRow && c.row + c.rs - 1 === belowRow);
  for (const c of spanning.sort((a, b) => b.cStart - a.cStart)) {
    const tagStart = out.lastIndexOf('<', c.cStart - 1);
    const tag = out.slice(tagStart, c.cStart);
    const newTag = tag.replace(/rowspan="(\d+)"/, `rowspan="${c.rs + 1}"`);
    out = out.slice(0, tagStart) + newTag + out.slice(c.cStart);
  }
  return { md: out, extended: spanning.length };
}

const report = {};
for (const key of ['A', 'B', 'C', 'D1', 'D2', 'E']) {
  if (only && !only.includes(key)) continue;
  const task = tasks[key];
  const spec = DOCS[key];
  const src = join(WORK, basename(task.input));
  const outName = task.output; // same extension as input: patch writes in place
  const outPath = variant === 'full' ? join(WORK, `${key}_full.${outName.split('.').pop()}`) : join(OUT, outName);
  for (const p of [outPath, outPath.replace(/\.(hwpx?)$/, '.rewrite.hwpx')]) if (existsSync(p)) rmSync(p);
  const log = { ops: [], seconds: 0 };
  const srcMd = join(WORK, `${key}.src.md`);
  // Parse to stdout (not -o): with -o kordoc rewrites image links to images/<name>/..., which patch
  // then treats as image edits (skipped) and falls back to a .rewrite.hwpx.
  const rp = kordoc([src, '--keep-layout-tables', ...spec.parse, '--silent']);
  log.seconds += rp.seconds;
  writeFileSync(srcMd, rp.stdout);
  let md = rp.stdout;
  const ordCache = {};
  const ord = (ti) => (ordCache[ti] ??= tableOrdinalByText(md, spec.tableText[ti]));
  // resolve all ordinals up-front on the pristine Markdown
  for (const ti of Object.keys(spec.tableText)) ord(ti);

  const opsToRun = task.ops.filter((op) => !(variant === 'norow' && (op.op === 'insert_row' || task.ops.indexOf(op) > task.ops.findIndex((o) => o.op === 'insert_row') && task.ops.some((o) => o.op === 'insert_row'))));
  for (const op of opsToRun) {
    const rec = { op: op.op, label: op.label ?? op.find, ok: false };
    try {
      if (op.op === 'set_cell') {
        rec.before = getCell(md, ord(op.table), op.nested, op.row, op.col);
        md = setCell(md, ord(op.table), op.nested, op.row, op.col, op.value);
        rec.ok = true;
      } else if (op.op === 'replace_in_cell') {
        rec.before = getCell(md, ord(op.table), op.nested, op.row, op.col);
        let find = op.find, replace = op.replace;
        if (!rec.before.includes(find)) {
          const nf = find.replace(/\s+/g, ' ');
          if (rec.before.includes(nf)) { rec.note = `find matched only after whitespace collapse: kordoc Markdown shows ${JSON.stringify(nf)}`; find = nf; }
        }
        const r = replaceInCell(md, ord(op.table), op.nested, op.row, op.col, find, replace);
        md = r.md; rec.occurrences_in_cell = r.count; rec.ok = true;
      } else if (op.op === 'replace_all') {
        const r = replaceAllMd(md, op.find, op.replace);
        md = r.md; rec.count = r.count; rec.expect = op.expect_count; rec.how = r.how; rec.ok = r.count > 0;
      } else if (op.op === 'insert_row') {
        const r = insertRowBelow(md, ord(op.table), op.below_row);
        md = r.md; rec.extended_rowspans = r.extended; rec.ok = true;
      } else if (op.op === 'read_all_text') {
        const pt = join(WORK, `${key}.plain.txt`);
        const r = kordoc([src, '--plain', '--no-images', '--silent', '-o', pt]);
        const txt = readFileSync(pt, 'utf8');
        rec.seconds = r.seconds; rec.chars = txt.length; rec.chars_no_ws = txt.replace(/\s+/g, '').length; rec.ok = r.status === 0;
      }
    } catch (e) { rec.error = String(e.message || e); }
    log.ops.push(rec);
  }
  const edited = join(WORK, `${key}.edited.md`);
  writeFileSync(edited, md);
  const pr = kordoc(['patch', src, edited, '-o', outPath, '--json']);
  log.seconds += pr.seconds;
  log.patch = { status: pr.status, seconds: pr.seconds };
  try { log.patch.result = JSON.parse(pr.stdout); } catch { log.patch.stdout = pr.stdout.slice(0, 2000); }
  log.patch.stderr = pr.stderr.slice(0, 1500);
  // kordoc's fallback copy (all edits, HWP converted to HWPX) is published as outputs/<key>.hwpx
  const rw = outPath.replace(/\.(hwpx?)$/, '.rewrite.hwpx');
  if (existsSync(rw) && outName.endsWith('.hwp')) {
    const pub = join(OUT, `${key}.hwpx`);
    copyFileSync(rw, pub); rmSync(rw);
    log.rewrite_published_as = basename(pub);
  }
  // Self-check by re-reading the output(s) with kordoc
  const outs = [outPath, rw];
  if (log.rewrite_published_as) outs.push(join(OUT, log.rewrite_published_as));
  for (let i = outs.length - 1; i >= 0; i--) if (!existsSync(outs[i]) || outs.indexOf(outs[i]) !== i) outs.splice(i, 1);
  log.outputs = outs.map((o) => basename(o));
  log.check = {};
  for (const o of outs) {
    const backMd = join(WORK, `${key}.back.${basename(o)}.md`);
    const rb = kordoc([o, '--keep-layout-tables', ...spec.parse, '--silent']);
    if (rb.status !== 0) { log.check[basename(o)] = { error: rb.stderr.slice(0, 500) }; continue; }
    writeFileSync(backMd, rb.stdout);
    const back = rb.stdout;
    const ordB = {};
    const ob = (ti) => (ordB[ti] ??= tableOrdinalByText(back, spec.tableText[ti]));
    const res = [];
    // If a row was inserted (and actually exists in this output), rows below it shift by one for ops issued before the insert.
    const insIdx = opsToRun.findIndex((x) => x.op === 'insert_row');
    let rowInserted = false;
    if (insIdx >= 0) {
      try { rowInserted = parseTable(back, resolveTable(back, ob(opsToRun[insIdx].table), [])).rows.length === 9; } catch {}
    }
    for (const [i, op] of opsToRun.entries()) {
      let ok = null, got;
      const row = (rowInserted && i < insIdx && op.row > opsToRun[insIdx].below_row) ? op.row + 1 : op.row;
      try {
        if (op.op === 'set_cell') {
          got = getCell(back, ob(op.table), op.nested, row, op.col);
          ok = norm(got) === norm(op.value.split('\n').join('<br>'));
        } else if (op.op === 'replace_in_cell') {
          got = getCell(back, ob(op.table), op.nested, row, op.col);
          ok = norm(got).includes(norm(op.replace));
        } else if (op.op === 'replace_all') {
          const plainBack = back.replace(/\*\*/g, '');
          const c = plainBack.split(op.replace).length - 1;
          got = `occurrences of replace text: ${c}`; ok = c === op.expect_count;
        } else if (op.op === 'insert_row') {
          const t = resolveTable(back, ob(op.table), []);
          const n = parseTable(back, t).rows.length;
          got = `rows=${n}`; ok = n === 9;
        } else continue;
      } catch (e) { got = String(e.message); ok = false; }
      res.push({ op: op.op, label: op.label ?? op.find, ok, got: typeof got === 'string' ? got.slice(0, 160) : got });
    }
    log.check[basename(o)] = res;
  }
  log.variant = variant || 'default';
  report[key + (variant ? `_${variant}` : '')] = log;
  const okN = (o) => (log.check[o] || []).filter?.((x) => x.ok).length;
  console.log(key, 'patch', pr.status, pr.seconds + 's', 'outputs', log.outputs.join(','), log.outputs.map((o) => `${o}:${okN(o)}/${(log.check[o] || []).length}`).join(' '));
}
const prev = existsSync(join(OUT, 'cli_run.json')) ? JSON.parse(readFileSync(join(OUT, 'cli_run.json'), 'utf8')) : {};
writeFileSync(join(OUT, 'cli_run.json'), JSON.stringify({ ...prev, ...report }, null, 2));
