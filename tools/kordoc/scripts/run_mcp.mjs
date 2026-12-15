// MCP run: same edits as the CLI run, but through the kordoc MCP server (stdio JSON-RPC):
//   parse_document(keep_layout_tables) -> edit Markdown -> patch_document -> parse_document(output) -> check
// Also exercises fill_form (label-based filler) on A and B, and place_seal as the image op probe on A.
import { McpClient } from './mcp_client.mjs';
import { WORK, OUT, BENCH } from './run.mjs';
import { applyOps, checkOps, DOCS } from './edits.mjs';
import { readFileSync, writeFileSync, existsSync, mkdirSync, rmSync, copyFileSync } from 'node:fs';
import { join, basename } from 'node:path';

const tasks = JSON.parse(readFileSync(join(BENCH, 'tasks', 'tasks.json'), 'utf8'));
const MOUT = join(OUT, 'mcp');
mkdirSync(MOUT, { recursive: true });
const c = new McpClient();
await c.init();
const text = (r) => (r.result?.content ?? []).map((p) => p.text ?? '').join('\n');

async function parseMd(file, keepEmptyCols) {
  let all = '', offset = 0, secs = 0;
  for (let guard = 0; guard < 20; guard++) {
    const args = { file_path: file, keep_layout_tables: true };
    if (keepEmptyCols) args.keep_trailing_empty_cols = true;
    if (offset) args.char_offset = offset;
    const r = await c.call('parse_document', args);
    secs += r.seconds;
    if (r.result?.isError) throw new Error(text(r).slice(0, 500));
    let t = text(r);
    // strip the metadata header line the MCP server prepends: "[포맷: ... ]"
    t = t.replace(/^\[포맷:[^\n]*\]\n\n?/, '');
    const m = /char_offset[^0-9]{0,20}(\d+)/.exec(t.slice(-600));
    if (m && +m[1] > offset) {
      const cut = t.lastIndexOf('\n\n[');
      all += cut > 0 ? t.slice(0, cut) : t;
      offset = +m[1];
      continue;
    }
    all += t;
    break;
  }
  return { md: all, seconds: +secs.toFixed(3), pages: offset ? 'multi' : 'single' };
}

const report = { patch: {}, fill_form: {}, place_seal: {} };
const variants = [
  ['A', null], ['B', null], ['C', null], ['D1', 'norow'], ['D1', 'full'], ['D2', null], ['E', null],
];
for (const [key, variant] of variants) {
  const task = tasks[key];
  const src = join(WORK, basename(task.input));
  const ext = task.output.split('.').pop();
  const outPath = join(MOUT, variant === 'full' ? `${key}_full.${ext}` : task.output);
  for (const p of [outPath, outPath.replace(/\.(hwpx?)$/, '.rewrite.hwpx')]) if (existsSync(p)) rmSync(p);
  const rec = { variant: variant || 'default' };
  try {
    const p = await parseMd(src, DOCS[key].keepEmptyCols);
    rec.parse_seconds = p.seconds; rec.parse_paging = p.pages;
    let ops = task.ops.filter((o) => o.op !== 'read_all_text');
    if (variant === 'norow') { const i = ops.findIndex((o) => o.op === 'insert_row'); ops = ops.slice(0, i); }
    const { md, recs } = applyOps(p.md, key, ops);
    rec.edit = recs.filter((r) => !r.ok || r.note || r.count !== undefined);
    writeFileSync(join(WORK, `${key}${variant ? '_' + variant : ''}.mcp.edited.md`), md);
    const r = await c.call('patch_document', { file_path: src, edited_markdown: md, output_path: outPath });
    rec.patch_seconds = r.seconds; rec.isError = !!r.result?.isError;
    rec.patch_text = text(r).slice(0, 1500);
    const outs = [outPath, outPath.replace(/\.(hwpx?)$/, '.rewrite.hwpx')].filter(existsSync);
    rec.outputs = outs.map((o) => basename(o));
    rec.check = {};
    for (const o of outs) {
      const back = await parseMd(o, DOCS[key].keepEmptyCols);
      const res = checkOps(back.md, key, ops);
      rec.check[basename(o)] = { passed: res.filter((x) => x.ok).length, total: res.length, failed: res.filter((x) => !x.ok) };
    }
  } catch (e) { rec.error = String(e.message || e); }
  report.patch[key + (variant ? '_' + variant : '')] = rec;
  console.log('patch_document', key, variant || '', JSON.stringify({ s: rec.patch_seconds, outs: rec.outputs, check: Object.fromEntries(Object.entries(rec.check || {}).map(([k, v]) => [k, `${v.passed}/${v.total}`])), err: rec.error }));
}

// fill_form (label -> value) on A and B: kordoc's form filler. HWP input -> HWPX output (per tool description).
const fillCases = {
  A: { fields: JSON.parse(readFileSync(join(WORK, '..', 'scripts', 'A_fill_fields.json'), 'utf8')) },
  B: {
    fields: {
      '업체명': '〔비공개 값〕', '대 표 자': '〔이름〕', '영업소재지': '〔비공개 값〕', '전화번호': '〔비공개 값〕',
      '사업자번호': '〔비공개 값〕', '법인등록번호': '〔비공개 값〕', '증명서 용도': '입찰 및 제안서 심사 제출용', '제 출 처': '〔비공개 값〕',
      '사 업 명': tasks.B.ops[8].value, '사업개요': tasks.B.ops[9].value, '계약번호': '〔비공개 값〕', '계약일자': '〔비공개 값〕', '계약기간': '〔비공개 값〕',
      '계약금액\n(VAT 포함)': '〔비공개 값〕', '완료일자': '〔비공개 값〕', '지분율(%)': '〔비공개 값〕', '실적(원)': '〔비공개 값〕',
    },
  },
};
for (const [key, fc] of Object.entries(fillCases)) {
  const src = join(WORK, basename(tasks[key].input));
  const out = join(MOUT, `${key}.fill_form.hwpx`);
  if (existsSync(out)) rmSync(out);
  const r = await c.call('fill_form', { file_path: src, fields: fc.fields, output_format: 'hwpx-preserve', output_path: out, mask_values: true });
  const rec = { seconds: r.seconds, isError: !!r.result?.isError, text: text(r).slice(0, 1200), output: existsSync(out) ? basename(out) : null };
  if (existsSync(out)) {
    const back = await parseMd(out, false);
    const ops = tasks[key].ops.filter((o) => o.op === 'set_cell');
    const res = checkOps(back.md, key, ops);
    rec.check = { passed: res.filter((x) => x.ok).length, total: res.length, failed: res.filter((x) => !x.ok) };
  }
  report.fill_form[key] = rec;
  console.log('fill_form', key, JSON.stringify({ s: rec.seconds, out: rec.output, check: rec.check && `${rec.check.passed}/${rec.check.total}`, err: rec.isError ? rec.text.slice(0, 200) : undefined }));
}

// Optional A image op: kordoc has no "insert image into cell"; the closest is place_seal (floating image on an anchor).
{
  const src = join(OUT, 'A.hwp'); // CLI-filled A
  const out = join(MOUT, 'A.image_place_seal.hwpx');
  if (existsSync(out)) rmSync(out);
  const r = await c.call('place_seal', { file_path: src, image_path: join(WORK, 'sample_photo.png'), anchor: '〔앵커 문구〕', mode: 'right', size_mm: 30, output_path: out });
  report.place_seal.A = { seconds: r.seconds, isError: !!r.result?.isError, text: text(r).slice(0, 800), output: existsSync(out) ? basename(out) : null };
  console.log('place_seal', JSON.stringify(report.place_seal.A).slice(0, 600));
}

writeFileSync(join(OUT, 'mcp_run.json'), JSON.stringify(report, null, 2));
c.close();
