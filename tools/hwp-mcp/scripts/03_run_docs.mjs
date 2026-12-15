// Run the benchmark tasks (tasks/tasks.json) with hwp-mcp v0.4.0 (full profile) over stdio.
// usage: node 03_run_docs.mjs A [B C D1 D2 E]
// Every tool call is logged with wall time to logs/run_<doc>.json.
import { readFileSync, writeFileSync, copyFileSync, mkdirSync, existsSync, rmSync } from "node:fs";
import { resolve } from "node:path";
import { startServer, TOOL_ROOT, BENCH_ROOT } from "./rpc.mjs";

const fwd = (p) => p.replace(/\\/g, "/");
const W = fwd(resolve(TOOL_ROOT, "work"));
const O = fwd(resolve(BENCH_ROOT, "outputs", "hwp-mcp"));
const I = fwd(resolve(BENCH_ROOT, "inputs"));
const TASKS = JSON.parse(readFileSync(resolve(BENCH_ROOT, "tasks", "tasks.json"), "utf8"));
mkdirSync(resolve(TOOL_ROOT, "logs"), { recursive: true });
mkdirSync(O, { recursive: true });

const srv = await startServer({ profile: "full", extraEnv: { PATH: `C:\\Windows\\System32;${process.env.PATH}` } });
await srv.waitEngine();

let LOG = [];
async function call(op, tool, args) {
  const r = await srv.call(tool, args);
  let json = null;
  try { json = JSON.parse(r.text); } catch { /* plain text */ }
  const entry = { op, tool, args, seconds: +r.seconds.toFixed(4), isError: r.isError, text: r.text.length > 4000 ? r.text.slice(0, 4000) + "…" : r.text };
  LOG.push(entry);
  console.log(`[${op}] ${tool} ${r.seconds.toFixed(3)}s ${r.isError ? "ERROR " : ""}${r.text.replace(/\s+/g, " ").slice(0, 300)}`);
  return { ...r, json };
}
const planFailed = (r) => r.isError || (r.json && Array.isArray(r.json.invalid) && r.json.invalid.length > 0);

// Chain helper: each edit writes a new file; the next edit reads it.
function chain(doc, ext, start) {
  let n = 0;
  let cur = start;
  return {
    get cur() { return cur; },
    next() { n += 1; return `${W}/${doc}_step${String(n).padStart(3, "0")}.${ext}`; },
    commit(p) { cur = p; },
  };
}

// Multi-paragraph cell fill: first line via run_plan set_cell (keepStyle), then
// for each further line split the last cell paragraph at its end and insert text.
async function fillCellMultiline(opId, ch, table, row, col, lines) {
  const out0 = ch.next();
  const r0 = await call(opId, "hwp_run_plan", { plan: { planVersion: "1.0", input: ch.cur, output: out0,
    steps: [{ action: "set_cell", table, row, col, text: lines[0], keepStyle: true }] } });
  if (planFailed(r0)) return { ok: false, why: r0.text.slice(0, 500), calls: 1 };
  ch.commit(out0);
  let calls = 1;
  for (let k = 1; k < lines.length; k++) {
    const prevLen = [...lines[k - 1]].length;
    const o1 = ch.next();
    const rs = await call(opId, "hwp_split_paragraph_in_cell", { path: ch.cur, table, row, col, cellPara: k - 1, offset: prevLen, output: o1 });
    calls++;
    if (rs.isError) return { ok: false, why: `split cellPara ${k - 1}: ${rs.text.slice(0, 400)}`, calls };
    ch.commit(o1);
    if (lines[k].length > 0) {
      const o2 = ch.next();
      const ri = await call(opId, "hwp_insert_text_in_cell", { path: ch.cur, table, row, col, cellPara: k, offset: 0, text: lines[k], output: o2 });
      calls++;
      if (ri.isError) return { ok: false, why: `insert cellPara ${k}: ${ri.text.slice(0, 400)}`, calls };
      ch.commit(o2);
    }
  }
  return { ok: true, calls };
}

async function exportTables(op, path) {
  const r = await call(op, "hwp_export_tables", { path });
  return r.json;
}
const cellText = (tables, t, row, col, nested) => {
  let tb = tables.tables.find((x) => x.index === t);
  for (const n of nested ?? []) {
    const c = tb.cells.find((x) => x.row === n.row && x.col === n.col);
    tb = c.nested[n.index];
  }
  return tb.cells.find((x) => x.row === row && x.col === col)?.text;
};
const sumSeconds = () => +LOG.reduce((a, e) => a + (e.op.startsWith("verify") || e.op.startsWith("probe") ? 0 : e.seconds), 0).toFixed(3);

const DOCS = {};

// ---------------- A ----------------
DOCS.A = async () => {
  const task = TASKS.A;
  const ch = chain("A", "hwp", `${W}/A_form.hwp`);
  const ops = [];
  const single = task.ops.filter((o) => !o.value.includes("\n"));
  const multi = task.ops.filter((o) => o.value.includes("\n"));
  // single-line cells in one atomic plan
  const out = ch.next();
  const r = await call("A-set_cells", "hwp_run_plan", { plan: { planVersion: "1.0", input: ch.cur, output: out,
    steps: single.map((o) => ({ action: "set_cell", table: o.table, row: o.row, col: o.col, text: o.value, keepStyle: true })) } });
  const okPlan = !planFailed(r);
  if (okPlan) ch.commit(out);
  for (const o of single) ops.push({ op: `set_cell T${o.table}(${o.row},${o.col})`, ok: okPlan, why: okPlan ? "" : r.text.slice(0, 300) });
  // multi-paragraph cell
  for (const o of multi) {
    const res = await fillCellMultiline("A-multiline", ch, o.table, o.row, o.col, o.value.split("\n"));
    ops.push({ op: `set_cell T${o.table}(${o.row},${o.col}) multi-paragraph`, ok: res.ok, why: res.ok ? `hwp_set_cell/run_plan reject \\n; done with 1 set_cell + ${res.calls - 1} split/insert calls` : res.why });
  }
  // optional image at end of the 사용결과 cell
  const lines = multi[0].value.split("\n");
  const outImg = ch.next();
  const ri = await call("A-insert_image", "hwp_insert_picture", { path: ch.cur, image: fwd(resolve(BENCH_ROOT, "tasks", "sample_photo.png")),
    table: 1, row: 5, col: 1, cellPara: lines.length - 1, offset: [...lines[lines.length - 1]].length, output: outImg });
  const imgOk = !ri.isError;
  if (imgOk) ch.commit(outImg);
  ops.push({ op: "insert_image (optional)", ok: imgOk, why: imgOk ? "" : ri.text.slice(0, 300), optional: true });
  copyFileSync(ch.cur, `${O}/A.hwp`);
  // verify with the tool's own reader
  const tb = await exportTables("verify-A", `${O}/A.hwp`);
  const check = task.ops.map((o) => ({ cell: `T${o.table}(${o.row},${o.col})`, match: cellText(tb, o.table, o.row, o.col) === o.value, got: (cellText(tb, o.table, o.row, o.col) ?? "").slice(0, 80) }));
  return { ops, check, output: "outputs/hwp-mcp/A.hwp" };
};

// ---------------- B ----------------
DOCS.B = async () => {
  const task = TASKS.B;
  const ops = [];
  const sets = task.ops.filter((o) => o.op === "set_cell");
  const rep = task.ops.find((o) => o.op === "replace_in_cell");
  // 1) the advertised hwp_set_cell only addresses top-level tables
  const r1 = await call("B-set_cell-nested", "hwp_set_cell", { path: `${W}/B_blank.hwp`, table: 0, row: sets[0].row, col: sets[0].col, text: sets[0].value, dryRun: true });
  // 2) run_plan fill_template with an owner path into the nested cell (only nested-capable API)
  const n = 0; // nested table sits in outer cell 0, cell paragraph 1 (containerPath from hwp_export_tables)
  const tb = await exportTables("probe-B", `${W}/B_blank.hwp`);
  const nestedCells = tb.tables[0].cells[0].nested[0].cells;
  const idxOf = (row, col) => nestedCells.findIndex((c) => c.row === row && c.col === col);
  const bindings = sets.map((o, i) => ({ key: `k${i}`, target: { kind: "textRange", start: 0, end: 0,
    path: [{ kind: "paragraph", index: 0 }, { kind: "control", index: 0 }, { kind: "cell", index: 0 }, { kind: "paragraph", index: 1 },
      { kind: "control", index: 0 }, { kind: "cell", index: idxOf(o.row, o.col) }, { kind: "paragraph", index: 0 }] } }));
  const record = Object.fromEntries(sets.map((o, i) => [`k${i}`, o.value]));
  const r2 = await call("B-fill_template-nested", "hwp_run_plan", { plan: { planVersion: "1.0", input: `${W}/B_blank.hwp`, output: `${W}/B_ft.hwp`,
    steps: [{ action: "fill_template", request: { scope: { sectionIndex: 0, start: 1, end: 2 }, bindings, record } }] } });
  const ftOk = !planFailed(r2);
  const why = `hwp_set_cell: ${r1.text.slice(0, 160)} | hwp_run_plan fill_template: ${(r2.json?.invalid?.[0]?.reason ?? r2.text).slice(0, 200)}`;
  for (const o of sets) ops.push({ op: `set_cell nested(0,0,0) (${o.row},${o.col})`, ok: ftOk, why: ftOk ? "" : why });
  // 3) replace_in_cell: find string is unique in the document -> hwp_replace_text
  const src = ftOk ? `${W}/B_ft.hwp` : `${W}/B_blank.hwp`;
  const dry = await call("B-replace-dry", "hwp_replace_text", { path: src, find: rep.find, replace: rep.replace, dryRun: true });
  let repOk = false;
  if (dry.json?.replacedCount === 1) {
    const rr = await call("B-replace", "hwp_replace_text", { path: src, find: rep.find, replace: rep.replace, output: `${W}/B_final.hwp` });
    repOk = !rr.isError && rr.json?.replacedCount === 1;
  }
  ops.push({ op: "replace_in_cell nested (4,7)", ok: repOk, why: repOk ? "find string occurs once in the document (dryRun count 1), so document-wide hwp_replace_text hits only this cell" : dry.text.slice(0, 300) });
  copyFileSync(repOk ? `${W}/B_final.hwp` : src, `${O}/B.hwp`);
  const tv = await exportTables("verify-B", `${O}/B.hwp`);
  const check = task.ops.map((o) => ({ cell: `(${o.row},${o.col})`, got: (cellText(tv, 0, o.row, o.col, o.nested) ?? "").slice(0, 60) }));
  return { ops, check, output: "outputs/hwp-mcp/B.hwp" };
};

// ---------------- C ----------------
DOCS.C = async () => {
  const task = TASKS.C;
  const ops = [];
  const ch = chain("C", "hwpx", `${W}/C_rfp.hwpx`);
  // occurrence indices were found with hwp_search (logs/probe1.json, probe2.json)
  const occ = { "□ 업체명:": 3, "년        월": 1, "□ 동의": 0 };
  const top = task.ops.filter((o) => o.nested.length === 0);
  const steps = top.map((o) => o.op === "set_cell"
    ? { action: "set_cell", table: o.table, row: o.row, col: o.col, text: o.value, keepStyle: true }
    : { action: "replace_text", find: o.find, replace: o.replace, ...(occ[o.find] !== undefined ? { occurrence: occ[o.find] } : {}) });
  const out1 = ch.next();
  const r1 = await call("C-plan-top", "hwp_run_plan", { plan: { planVersion: "1.0", input: ch.cur, output: out1, steps } });
  const ok1 = !planFailed(r1);
  if (ok1) ch.commit(out1);
  for (const o of top) ops.push({ op: `${o.op} T${o.table}(${o.row},${o.col})`, ok: ok1, why: ok1 ? "" : r1.text.slice(0, 300) });
  // nested cells: run_plan fill_template (must be a lone step), one plan per container table
  const tb = await exportTables("probe-C", ch.cur);
  const groups = {};
  for (const o of task.ops.filter((x) => x.nested.length > 0)) (groups[o.table] ??= []).push(o);
  for (const [t, list] of Object.entries(groups)) {
    const T = tb.tables.find((x) => x.index === +t);
    const bindings = list.map((o, i) => {
      const nst = o.nested[0];
      const outerIdx = T.cells.findIndex((c) => c.row === nst.row && c.col === nst.col);
      const nt = T.cells[outerIdx].nested[nst.index];
      const cellPara = nt.containerPath[nt.containerPath.length - 1].paragraph;
      const innerIdx = nt.cells.findIndex((c) => c.row === o.row && c.col === o.col);
      return { key: `k${i}`, target: { kind: "textRange", start: 0, end: 0, path: [
        { kind: "paragraph", index: 0 }, { kind: "control", index: T.control }, { kind: "cell", index: outerIdx }, { kind: "paragraph", index: cellPara },
        { kind: "control", index: 0 }, { kind: "cell", index: innerIdx }, { kind: "paragraph", index: 0 }] } };
    });
    const record = Object.fromEntries(list.map((o, i) => [`k${i}`, o.value]));
    const out = ch.next();
    const r = await call(`C-fill_template-T${t}`, "hwp_run_plan", { plan: { planVersion: "1.0", input: ch.cur, output: out,
      steps: [{ action: "fill_template", request: { scope: { sectionIndex: T.section, start: T.paragraph, end: T.paragraph + 1 }, bindings, record } }] } });
    const ok = !planFailed(r);
    if (ok) ch.commit(out);
    for (const o of list) ops.push({ op: `set_cell T${o.table} nested(${o.nested[0].row},${o.nested[0].col},${o.nested[0].index}) (${o.row},${o.col})`, ok, why: ok ? "via hwp_run_plan fill_template textRange owner path" : (r.json?.invalid?.[0]?.reason ?? r.text).slice(0, 300) });
  }
  copyFileSync(ch.cur, `${O}/C.hwpx`);
  const tv = await exportTables("verify-C", `${O}/C.hwpx`);
  const check = task.ops.map((o) => ({ cell: `T${o.table}${o.nested.length ? "n" : ""}(${o.row},${o.col})`, got: (cellText(tv, o.table, o.row, o.col, o.nested) ?? "").slice(0, 70) }));
  return { ops, check, output: "outputs/hwp-mcp/C.hwpx" };
};

// ---------------- D1 ----------------
DOCS.D1 = async () => {
  const task = TASKS.D1;
  const ops = [];
  const ch = chain("D1", "hwp", `${W}/D1_summary.hwp`);
  const idxInsert = task.ops.findIndex((o) => o.op === "insert_row");
  const before = task.ops.slice(0, idxInsert);
  const single = before.filter((o) => !o.value.includes("\n"));
  const multi = before.filter((o) => o.value.includes("\n"));
  const out = ch.next();
  const r = await call("D1-set_cells", "hwp_run_plan", { plan: { planVersion: "1.0", input: ch.cur, output: out,
    steps: single.map((o) => ({ action: "set_cell", table: o.table, row: o.row, col: o.col, text: o.value, keepStyle: true })) } });
  const ok = !planFailed(r);
  if (ok) ch.commit(out);
  for (const o of single) ops.push({ op: `set_cell (${o.row},${o.col})`, ok, why: ok ? "" : r.text.slice(0, 300) });
  for (const o of multi) {
    const res = await fillCellMultiline("D1-multiline", ch, o.table, o.row, o.col, o.value.split("\n"));
    ops.push({ op: `set_cell (${o.row},${o.col}) multi-paragraph`, ok: res.ok, why: res.ok ? `\\n rejected by set_cell; 1 set_cell + ${res.calls - 1} split/insert calls` : res.why });
  }
  const ins = task.ops[idxInsert];
  const outIns = ch.next();
  const ri = await call("D1-insert_row", "hwp_insert_row", { path: ch.cur, table: ins.table, row: ins.below_row, below: true, output: outIns });
  const insOk = !ri.isError;
  if (insOk) ch.commit(outIns);
  ops.push({ op: "insert_row below 6", ok: insOk, why: insOk ? "" : ri.text.slice(0, 300) });
  for (const o of task.ops.slice(idxInsert + 1)) {
    const o2 = ch.next();
    const r2 = await call("D1-set_new_row", "hwp_run_plan", { plan: { planVersion: "1.0", input: ch.cur, output: o2,
      steps: [{ action: "set_cell", table: o.table, row: o.row, col: o.col, text: o.value, keepStyle: true }] } });
    const ok2 = !planFailed(r2);
    if (ok2) ch.commit(o2);
    ops.push({ op: `set_cell new row (${o.row},${o.col})`, ok: ok2, why: ok2 ? "" : r2.text.slice(0, 300) });
  }
  copyFileSync(ch.cur, `${O}/D1.hwp`);
  const tv = await exportTables("verify-D1", `${O}/D1.hwp`);
  const T = tv.tables[0];
  const check = { rows: T.rows, cols: T.cols, leftMerge: T.cells.find((c) => c.row === 1 && c.col === 0), row7: T.cells.filter((c) => c.row === 7).map((c) => c.text), row8: T.cells.filter((c) => c.row === 8).map((c) => c.text), row2: T.cells.filter((c) => c.row === 2).map((c) => c.text) };
  return { ops, check, output: "outputs/hwp-mcp/D1.hwp" };
};

// ---------------- D2 ----------------
DOCS.D2 = async () => {
  const task = TASKS.D2;
  const ops = [];
  const [rc, ra] = task.ops;
  const d1 = await call("D2-replace_in_cell-dry", "hwp_replace_text", { path: `${W}/D2_career.hwp`, find: rc.find, replace: rc.replace, dryRun: true });
  let cur = `${W}/D2_career.hwp`;
  if (d1.json?.replacedCount === 1) {
    const r = await call("D2-replace_in_cell", "hwp_replace_text", { path: cur, find: rc.find, replace: rc.replace, output: `${W}/D2_s1.hwp` });
    const ok = !r.isError && r.json?.replacedCount === 1;
    if (ok) cur = `${W}/D2_s1.hwp`;
    ops.push({ op: "replace_in_cell (1,3)", ok, why: ok ? "find string unique in document (count 1) -> hwp_replace_text" : r.text.slice(0, 300) });
  } else ops.push({ op: "replace_in_cell (1,3)", ok: false, why: `count ${d1.json?.replacedCount}` });
  const r2 = await call("D2-replace_all", "hwp_replace_text", { path: cur, find: ra.find, replace: ra.replace, output: `${W}/D2_s2.hwp` });
  const ok2 = !r2.isError && r2.json?.replacedCount === ra.expect_count;
  if (!r2.isError) cur = `${W}/D2_s2.hwp`;
  ops.push({ op: "replace_all", ok: ok2, why: `replacedCount=${r2.json?.replacedCount} expect=${ra.expect_count}` });
  copyFileSync(cur, `${O}/D2.hwp`);
  const s = await call("verify-D2", "hwp_search", { path: `${O}/D2.hwp`, query: "〔비공개 값: 바꾼 뒤〕" });
  const s2 = await call("verify-D2b", "hwp_search", { path: `${O}/D2.hwp`, query: "☑ 앱·웹 개발 및 고도화" });
  return { ops, check: { newCount: s.json?.matchCount, checkbox: s2.json?.matchCount }, output: "outputs/hwp-mcp/D2.hwp" };
};

// ---------------- E ----------------
DOCS.E = async () => {
  const task = TASKS.E;
  const ops = [];
  const rt = await call("E-read_all_text(rhwp hwp_export_text)", "hwp_export_text", { path: `${W}/E_plan.hwp` });
  const pages = rt.json?.pages ?? [];
  const chars = pages.reduce((a, p) => a + [...(p.text ?? "")].length, 0);
  const rl = await call("E-read_all_text(local read_hwp_text)", "read_hwp_text", { file_path: `${W}/E_plan.hwp` });
  ops.push({ op: "read_all_text", ok: !rt.isError, why: "", seconds: rt.seconds, chars, pageCount: rt.json?.pageCount, localReadSeconds: rl.seconds, localChars: [...rl.text].length });
  const rep = task.ops[1];
  const r = await call("E-replace_all", "hwp_replace_text", { path: `${W}/E_plan.hwp`, find: rep.find, replace: rep.replace, output: `${O}/E.hwp` });
  const ok = !r.isError && r.json?.replacedCount === rep.expect_count;
  ops.push({ op: "replace_all (append sentence)", ok, why: `replacedCount=${r.json?.replacedCount} expect=${rep.expect_count}`, changedPages: r.json?.changedPages ?? null });
  const info = await call("verify-E", "hwp_info", { path: `${O}/E.hwp` });
  const info0 = await call("verify-E0", "hwp_info", { path: `${W}/E_plan.hwp` });
  return { ops, check: { after: info.text.slice(0, 600), before: info0.text.slice(0, 600) }, output: "outputs/hwp-mcp/E.hwp" };
};

const results = {};
for (const d of process.argv.slice(2)) {
  LOG = [];
  const t0 = performance.now();
  let res;
  try { res = await DOCS[d](); } catch (e) { res = { crash: String(e?.stack ?? e) }; console.error(e); }
  res.toolSeconds = sumSeconds();
  res.wallSeconds = +((performance.now() - t0) / 1000).toFixed(3);
  res.calls = LOG.length;
  results[d] = res;
  writeFileSync(resolve(TOOL_ROOT, "logs", `run_${d}.json`), JSON.stringify({ result: res, log: LOG }, null, 2));
  console.log(`== ${d}: ${JSON.stringify({ ops: res.ops?.map((o) => [o.op, o.ok]), toolSeconds: res.toolSeconds })}`);
  console.log(`   check: ${JSON.stringify(res.check)?.slice(0, 2500)}`);
}
await srv.close();
