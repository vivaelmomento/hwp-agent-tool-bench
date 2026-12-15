// Benchmark driver for devxoul/hwpilot (commit 7471fdf) on tasks/tasks.json.
// Every document change goes through the hwpilot CLI (scripts/hwpilot.sh).
// replace_in_cell / replace_all have no native hwpilot command; they are composed from
// hwpilot's own read/find output + `table edit` / `edit text` (whole-paragraph rewrite).
// Operations that hwpilot cannot address, or that it would only perform destructively,
// are recorded as failures and not applied.
//
// Usage: node run_bench.mjs [A B C D1 D2 E]
import { spawnSync } from 'node:child_process'
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url))
const ROOT = resolve(HERE, '../../..')
const WRAPPER = join(HERE, 'hwpilot.sh')
const OUT = join(ROOT, 'outputs/hwpilot')
const LOGDIR = join(HERE, '../logs')
mkdirSync(OUT, { recursive: true })
mkdirSync(LOGDIR, { recursive: true })

const tasks = JSON.parse(readFileSync(join(ROOT, 'tasks/tasks.json'), 'utf8'))

function hw(args) {
  const t0 = process.hrtime.bigint()
  const r = spawnSync('bash', [WRAPPER, ...args], { encoding: 'utf8', maxBuffer: 256 * 1024 * 1024 })
  const sec = Number(process.hrtime.bigint() - t0) / 1e9
  let json = null
  try {
    json = JSON.parse(r.stdout)
  } catch {}
  return { args, rc: r.status, sec: +sec.toFixed(3), stdout: r.stdout, stderr: r.stderr, json }
}

function short(res) {
  return { args: res.args, rc: res.rc, sec: res.sec, out: (res.stdout || '').slice(0, 400), err: (res.stderr || '').slice(0, 400) }
}

// One record per task op.
function makeDoc(id) {
  const t = tasks[id]
  const out = join(OUT, t.output)
  copyFileSync(join(ROOT, t.input), out)
  return { id, file: out, ops: [], toolSeconds: 0 }
}

function record(doc, opIndex, op, status, why, cmds = [], extra = {}) {
  const sec = cmds.reduce((s, c) => s + c.sec, 0)
  doc.toolSeconds += sec
  doc.ops.push({ opIndex, op: op.op, label: op.label ?? op.where ?? '', status, why, sec: +sec.toFixed(3), cmds: cmds.map(short), ...extra })
  console.log(`[${doc.id}#${opIndex}] ${op.op} ${op.label ?? ''} -> ${status}${why ? ' : ' + why : ''} (${sec.toFixed(2)}s)`)
}

// set_cell via `table edit <ref> <text>`
function setCell(doc, i, op, ref) {
  const r = hw(['table', 'edit', doc.file, ref, op.value])
  if (r.rc === 0 && r.json?.success) record(doc, i, op, 'done', '', [r], { ref })
  else record(doc, i, op, 'failed', (r.json?.error ?? r.stderr ?? '').trim(), [r], { ref })
}

// replace_in_cell composed from hwpilot read + table edit on the paragraph that contains `find`.
// Note: `hwpilot read <file> <cellRef>` resolves c{C} by physical cell order for HWP 5.0
// ("Cell s0.t1.r4.c7 not found"), while `table read` / `table edit` use logical column
// addresses. So the cell is looked up in `table read` output instead.
function replaceInCell(doc, i, op, cellRef, { allowMultiPara = true } = {}) {
  const tableRef = cellRef.split('.').slice(0, 2).join('.')
  const rd = hw(['table', 'read', doc.file, tableRef])
  const cell = rd.json?.rows?.flatMap((r) => r.cells).find((c) => c.ref === cellRef)
  if (rd.rc !== 0 || !cell) {
    record(doc, i, op, 'failed', `table read failed or cell missing: ${(rd.json?.error ?? rd.stderr).trim()}`, [rd], { ref: cellRef })
    return
  }
  const paras = cell.paragraphs.map((p) => ({ ref: p.ref, text: p.runs.map((x) => x.text).join('') }))
  const hit = paras.findIndex((p) => p.text.includes(op.find))
  if (hit < 0) {
    record(doc, i, op, 'failed', `find text not present in ${cellRef}: ${JSON.stringify(paras)}`, [rd], { ref: cellRef })
    return
  }
  if (!allowMultiPara && paras.length > 1) {
    record(doc, i, op, 'failed', 'cell has several paragraphs and HWPX table edit ignores .pN (would wipe the other paragraphs)', [rd], { ref: cellRef })
    return
  }
  const target = paras.length > 1 ? paras[hit].ref : cellRef
  const newText = paras[hit].text.replace(op.find, op.replace)
  const ed = hw(['table', 'edit', doc.file, target, newText])
  if (ed.rc === 0 && ed.json?.success) record(doc, i, op, 'done', '', [rd, ed], { ref: target, before: paras[hit].text, after: newText })
  else record(doc, i, op, 'failed', (ed.json?.error ?? ed.stderr).trim(), [rd, ed], { ref: target })
}

// replace_all composed from `find --json` + per-match edit.
function replaceAll(doc, i, op) {
  const f = hw(['find', doc.file, op.find, '--json'])
  const matches = f.json?.matches ?? []
  const cmds = [f]
  let changed = 0
  const errors = []
  for (const m of matches) {
    const newText = m.text.split(op.find).join(op.replace)
    const isCell = /\.t\d+\.r\d+\.c\d+/.test(m.ref)
    const ed = isCell ? hw(['table', 'edit', doc.file, m.ref, newText]) : hw(['edit', 'text', doc.file, m.ref, newText])
    cmds.push(ed)
    if (ed.rc === 0 && ed.json?.success) changed += m.text.split(op.find).length - 1
    else errors.push(`${m.ref}: ${(ed.json?.error ?? ed.stderr).trim()}`)
  }
  const status = changed === op.expect_count && errors.length === 0 ? 'done' : changed > 0 ? 'partial' : 'failed'
  record(doc, i, op, status, errors.join('; '), cmds, { matches: matches.map((m) => m.ref), changed, expect: op.expect_count })
}

function fail(doc, i, op, why, cmds = []) {
  record(doc, i, op, 'failed', why, cmds)
}

const runners = {
  A() {
    const d = makeDoc('A')
    const ops = tasks.A.ops
    // tasks.json table 1 == hwpilot s0.t1 (no nested tables in A); cols are logical addresses.
    setCell(d, 0, ops[0], 's0.t1.r1.c1')
    setCell(d, 1, ops[1], 's0.t1.r1.c3')
    setCell(d, 2, ops[2], 's0.t1.r2.c1')
    setCell(d, 3, ops[3], 's0.t1.r3.c1')
    {
      // '사용결과' cell holds 2 guide paragraphs. hwpilot cannot add/delete paragraphs:
      // write the whole value into p0 ("\n" becomes an in-paragraph line break, 0x0A) and empty p1.
      const op = ops[4]
      const a = hw(['table', 'edit', d.file, 's0.t1.r5.c1.p0', op.value])
      const b = hw(['table', 'edit', d.file, 's0.t1.r5.c1.p1', ''])
      const ok = a.rc === 0 && b.rc === 0
      record(d, 4, op, ok ? 'partial' : 'failed',
        ok ? 'text written, but "\\n" is stored as line-break chars inside ONE paragraph (no paragraph split possible); 2nd guide paragraph emptied, not removed (empty paragraph remains); new text inherits guide-text char shape'
          : `${a.stdout} ${b.stdout}`,
        [a, b], { ref: 's0.t1.r5.c1.p0/.p1' })
    }
    setCell(d, 5, ops[5], 's0.t2.r0.c1')
    {
      const op = tasks.A.optional[0]
      const r = hw(['image', 'insert', d.file, join(ROOT, op.file)])
      record(d, 'opt0', op, r.rc === 0 ? 'done' : 'failed', (r.json?.error ?? r.stderr).trim(), [r])
    }
    return d
  },

  B() {
    const d = makeDoc('B')
    // Nested 13x9 table (inside outer 1x1 table 0) is flattened by hwpilot to s0.t1.
    tasks.B.ops.forEach((op, i) => {
      if (op.op === 'set_cell') setCell(d, i, op, `s0.t1.r${op.row}.c${op.col}`)
      else replaceInCell(d, i, op, `s0.t1.r${op.row}.c${op.col}`)
    })
    return d
  },

  C() {
    const d = makeDoc('C')
    tasks.C.ops.forEach((op, i) => {
      const ref = `s0.t${op.table}.r${op.row}.c${op.col}`
      if (op.nested.length > 0) {
        fail(d, i, op, `nested table (table ${op.table} > cell r${op.nested[0].row}c${op.nested[0].col} > table ${op.nested[0].index}) is not exposed by hwpilot read/list for HWPX and the ref grammar s{N}.t{M}.r{R}.c{C}[.p{P}] has no nested-table form`)
        return
      }
      if (op.op === 'set_cell') {
        setCell(d, i, op, ref)
        return
      }
      if (op.table === 100 && op.row === 3) {
        fail(d, i, op, 'cell text is "  전화:<hp:tab/>FAX:"; hwpilot read drops the tab ("  전화:FAX:") and table edit replaces the whole <hp:t> content with plain text, so the tab element cannot be preserved. Not applied (scratch run: tab lost, "FAX:" glued to the number).')
        return
      }
      if (op.table === 102) {
        replaceInCell(d, i, op, ref, { allowMultiPara: false })
        return
      }
      replaceInCell(d, i, op, ref)
    })
    return d
  },

  D1() {
    const d = makeDoc('D1')
    const ops = tasks.D1.ops
    for (let i = 0; i < 8; i++) setCell(d, i, ops[i], `s0.t0.r${ops[i].row}.c${ops[i].col}`)
    fail(d, 8, ops[8], 'no row-insert command in hwpilot (CLI: table read/edit/add/list only; README: "adding new rows or sections is not" supported)')
    fail(d, 9, ops[9], 'depends on insert_row (new row 7 does not exist; current row 7 is the 계 row), not applied')
    return d
  },

  D2() {
    const d = makeDoc('D2')
    const ops = tasks.D2.ops
    replaceInCell(d, 0, ops[0], 's0.t0.r1.c3')
    replaceAll(d, 1, ops[1])
    return d
  },

  E() {
    const d = makeDoc('E')
    const ops = tasks.E.ops
    {
      const r = hw(['text', d.file])
      const chars = r.json?.text?.length ?? 0
      writeFileSync(join(LOGDIR, 'E_text.json'), r.stdout)
      record(d, 0, ops[0], r.rc === 0 ? 'done' : 'failed', r.rc === 0 ? '' : r.stderr, [r], { chars, nonWhitespaceChars: (r.json?.text ?? '').replace(/\s/g, '').length })
    }
    replaceAll(d, 1, ops[1])
    return d
  },
}

const which = process.argv.slice(2).length ? process.argv.slice(2) : Object.keys(runners)
for (const id of which) {
  const doc = runners[id]()
  doc.toolSeconds = +doc.toolSeconds.toFixed(3)
  writeFileSync(join(LOGDIR, `${id}.log.json`), JSON.stringify(doc, null, 2))
  console.log(`== ${id}: tool seconds ${doc.toolSeconds}`)
}
