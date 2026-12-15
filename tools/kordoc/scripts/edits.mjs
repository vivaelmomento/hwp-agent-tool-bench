// Shared edit logic (same as run_cli.mjs) used by the MCP run.
import { allTables, resolveTable, setCell, replaceInCell, getCell, parseTable } from './mdtable.mjs';

export const DOCS = {
  A: { keepEmptyCols: false, tableText: { 1: '기업명', 2: '(서명 또는 인)' } },
  B: { keepEmptyCols: false, tableText: { 0: '수행실적증명서' } },
  C: { keepEmptyCols: true, tableText: { 100: '회사설립년도', 102: '수행실적 총괄표(최근 3년)', 68: '개인정보 수집 동의서', 104: '제안사 참여조직 및 인력현황', 113: '입찰공고번호' } },
  D1: { keepEmptyCols: false, tableText: { 0: '신기술 기반 솔루션 도입' } },
  D2: { keepEmptyCols: false, tableText: { 0: '제공 서비스 인력 경력요약서' } },
  E: { keepEmptyCols: false, tableText: {} },
};

export const norm = (s) => s.replace(/<br>/g, '\n').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&')
  .replace(/\*\*/g, '').replace(/[ \t ]+/g, ' ').split('\n').map((l) => l.trim()).filter(Boolean).join('\n');

export function tableOrdinalByText(md, text) {
  const tabs = allTables(md);
  const i = tabs.findIndex((t) => md.slice(t.start, t.end).replace(/\s+/g, ' ').includes(text));
  if (i < 0) throw new Error(`no md table containing ${JSON.stringify(text)}`);
  return i;
}

function plainIndexMap(md) {
  let plain = '', map = [];
  for (let i = 0; i < md.length; i++) {
    if (md.startsWith('**', i)) { i++; continue; }
    plain += md[i]; map.push(i);
  }
  return { plain, map };
}

export function replaceAllMd(md, find, replace) {
  const n = md.split(find).length - 1;
  if (n > 0) return { md: md.split(find).join(replace), count: n, how: 'exact' };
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

export function insertRowBelow(md, ord, belowRow) {
  const t = resolveTable(md, ord, []);
  const { rows } = parseTable(md, t);
  const trRe = /<tr\b[^>]*>[\s\S]*?<\/tr>/g;
  trRe.lastIndex = t.start;
  let m, k = -1, hit = null;
  while ((m = trRe.exec(md)) && m.index < t.end) { k++; if (k === belowRow) { hit = m; break; } }
  if (!hit) throw new Error('row not found');
  const newRow = '\n<tr>' + '<td></td>'.repeat(rows[belowRow].length) + '</tr>';
  let out = md.slice(0, hit.index + hit[0].length) + newRow + md.slice(hit.index + hit[0].length);
  const { grid } = parseTable(out, resolveTable(out, ord, []));
  const spanning = grid.filter((c) => c.rs > 1 && c.row <= belowRow && c.row + c.rs - 1 === belowRow);
  for (const c of spanning.sort((a, b) => b.cStart - a.cStart)) {
    const tagStart = out.lastIndexOf('<', c.cStart - 1);
    const newTag = out.slice(tagStart, c.cStart).replace(/rowspan="(\d+)"/, `rowspan="${c.rs + 1}"`);
    out = out.slice(0, tagStart) + newTag + out.slice(c.cStart);
  }
  return { md: out, extended: spanning.length };
}

// Apply task ops to kordoc Markdown. Returns { md, recs }.
export function applyOps(md, key, ops) {
  const spec = DOCS[key];
  const ordCache = {};
  for (const ti of Object.keys(spec.tableText)) ordCache[ti] = tableOrdinalByText(md, spec.tableText[ti]);
  const ord = (ti) => ordCache[ti];
  const recs = [];
  for (const op of ops) {
    const rec = { op: op.op, label: op.label ?? op.find, ok: false };
    try {
      if (op.op === 'set_cell') {
        md = setCell(md, ord(op.table), op.nested, op.row, op.col, op.value); rec.ok = true;
      } else if (op.op === 'replace_in_cell') {
        const before = getCell(md, ord(op.table), op.nested, op.row, op.col);
        let find = op.find;
        if (!before.includes(find) && before.includes(find.replace(/\s+/g, ' '))) { find = find.replace(/\s+/g, ' '); rec.note = 'whitespace-collapsed find'; }
        const r = replaceInCell(md, ord(op.table), op.nested, op.row, op.col, find, op.replace);
        md = r.md; rec.ok = true;
      } else if (op.op === 'replace_all') {
        const r = replaceAllMd(md, op.find, op.replace); md = r.md; rec.count = r.count; rec.ok = r.count > 0;
      } else if (op.op === 'insert_row') {
        md = insertRowBelow(md, ord(op.table), op.below_row).md; rec.ok = true;
      } else { rec.ok = null; }
    } catch (e) { rec.error = String(e.message || e); }
    recs.push(rec);
  }
  return { md, recs };
}

// Check ops on a re-read Markdown.
export function checkOps(back, key, ops) {
  const spec = DOCS[key];
  const ob = {};
  const ord = (ti) => (ob[ti] ??= tableOrdinalByText(back, spec.tableText[ti]));
  const insIdx = ops.findIndex((x) => x.op === 'insert_row');
  let rowInserted = false;
  if (insIdx >= 0) { try { rowInserted = parseTable(back, resolveTable(back, ord(ops[insIdx].table), [])).rows.length === 9; } catch {} }
  return ops.map((op, i) => {
    const row = (rowInserted && i < insIdx && op.row > ops[insIdx].below_row) ? op.row + 1 : op.row;
    let ok = null, got = '';
    try {
      if (op.op === 'set_cell') { got = getCell(back, ord(op.table), op.nested, row, op.col); ok = norm(got) === norm(op.value.split('\n').join('<br>')); }
      else if (op.op === 'replace_in_cell') { got = getCell(back, ord(op.table), op.nested, row, op.col); ok = norm(got).includes(norm(op.replace)); }
      else if (op.op === 'replace_all') { const c = back.replace(/\*\*/g, '').split(op.replace).length - 1; got = `count=${c}`; ok = c === op.expect_count; }
      else if (op.op === 'insert_row') { got = `rows=${parseTable(back, resolveTable(back, ord(op.table), [])).rows.length}`; ok = rowInserted; }
    } catch (e) { got = String(e.message); ok = false; }
    return { op: op.op, label: op.label ?? op.find, ok, got: String(got).slice(0, 160) };
  });
}
