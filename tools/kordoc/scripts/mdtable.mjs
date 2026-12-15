// Helpers to locate and rewrite a cell inside kordoc's Markdown output (HTML <table> blocks),
// so that edits can be handed back to `kordoc patch` (the tool's own round-trip editing API).
// Grid coordinates follow the logical (unmerged) grid, same convention as inputs/dump/*.tables.json.

// Find the top-level <table>...</table> blocks (balanced, nested tables kept inside).
export function findTables(md, from = 0, to = md.length) {
  const res = [];
  const re = /<\/?table\b[^>]*>/g;
  re.lastIndex = from;
  let depth = 0, start = -1, m;
  while ((m = re.exec(md)) && m.index < to) {
    if (m[0][1] !== '/') { if (depth === 0) start = m.index; depth++; }
    else { depth--; if (depth === 0) res.push({ start, end: m.index + m[0].length }); }
  }
  return res;
}

// Parse the rows/cells of one table block (only its own level; nested tables stay in cell content).
export function parseTable(md, t) {
  const inner0 = md.indexOf('>', t.start) + 1;
  const innerEnd = t.end - '</table>'.length;
  const tokRe = /<(\/?)(table|tr|td|th)\b([^>]*)>/g;
  tokRe.lastIndex = inner0;
  let depth = 0, m, rows = [], row = null, cell = null;
  while ((m = tokRe.exec(md)) && m.index < innerEnd) {
    const [all, close, tag, attrs] = m;
    if (tag === 'table') { depth += close ? -1 : 1; continue; }
    if (depth > 0) continue;
    if (tag === 'tr' && !close) { row = []; rows.push(row); }
    else if ((tag === 'td' || tag === 'th') && !close) {
      const cs = +(/colspan="(\d+)"/.exec(attrs)?.[1] ?? 1), rs = +(/rowspan="(\d+)"/.exec(attrs)?.[1] ?? 1);
      cell = { tag, cs, rs, cStart: m.index + all.length };
      row.push(cell);
    } else if ((tag === 'td' || tag === 'th') && close && cell) { cell.cEnd = m.index; cell = null; }
  }
  // Place cells on the logical grid.
  const occ = [];
  const grid = [];
  rows.forEach((r, ri) => {
    let c = 0;
    for (const cell of r) {
      while (occ[ri]?.[c]) c++;
      cell.row = ri; cell.col = c;
      for (let dr = 0; dr < cell.rs; dr++) for (let dc = 0; dc < cell.cs; dc++) {
        (occ[ri + dr] ??= [])[c + dc] = cell;
      }
      grid.push(cell);
      c += cell.cs;
    }
  });
  return { rows, grid, occ };
}

export function cellAt(md, t, row, col) {
  if (t.gfm) {
    const c = gfmCells(md, t)[row]?.[col];
    if (!c) throw new Error(`no gfm cell at r${row} c${col}`);
    return { ...c, gfm: true, text: md.slice(c.cStart, c.cEnd) };
  }
  const { occ } = parseTable(md, t);
  const cell = occ[row]?.[col];
  if (!cell) throw new Error(`no cell at r${row} c${col}`);
  return { ...cell, text: md.slice(cell.cStart, cell.cEnd) };
}

// GFM pipe tables (kordoc emits simple 1-level layout tables this way).
export function findGfmTables(md) {
  const res = [];
  const re = /(^|\n)((?:\|[^\n]*\|[ \t]*(?:\n|$))+)/g;
  let m;
  while ((m = re.exec(md))) {
    const start = m.index + m[1].length;
    res.push({ start, end: start + m[2].length, gfm: true });
  }
  return res;
}

// All top-level tables (HTML + GFM) in document order.
export function allTables(md) {
  const html = findTables(md);
  const gfm = findGfmTables(md).filter((g) => !html.some((h) => g.start >= h.start && g.start < h.end));
  return [...html, ...gfm].sort((a, b) => a.start - b.start);
}

function gfmCells(md, t) {
  const lines = [];
  let pos = t.start;
  for (const line of md.slice(t.start, t.end).split('\n')) {
    if (line.trim()) lines.push({ line, pos });
    pos += line.length + 1;
  }
  const rows = lines.filter((l) => !/^\|(\s*:?-{3,}:?\s*\|)+\s*$/.test(l.line));
  return rows.map(({ line, pos }) => {
    const cells = [];
    let i = line.indexOf('|');
    while (true) {
      const j = line.indexOf('|', i + 1);
      if (j < 0) break;
      cells.push({ cStart: pos + i + 1, cEnd: pos + j });
      i = j;
    }
    return cells;
  });
}

// Resolve a table address: top-level md table ordinal + nested path [{row,col,index}].
export function resolveTable(md, ordinal, nested = []) {
  let t = allTables(md)[ordinal];
  if (!t) throw new Error(`no md table #${ordinal}`);
  for (const n of nested) {
    const c = cellAt(md, t, n.row, n.col);
    const inner = findTables(md, c.cStart, c.cEnd);
    t = inner[n.index ?? 0];
    if (!t) throw new Error(`no nested table at r${n.row} c${n.col}`);
  }
  return t;
}

const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

export function setCell(md, ordinal, nested, row, col, value) {
  const t = resolveTable(md, ordinal, nested);
  const c = cellAt(md, t, row, col);
  const html = value.split('\n').map(esc).join('<br>');
  return md.slice(0, c.cStart) + (c.gfm ? ` ${html.replace(/\|/g, '\\|')} ` : html) + md.slice(c.cEnd);
}

export function replaceInCell(md, ordinal, nested, row, col, find, replace) {
  const t = resolveTable(md, ordinal, nested);
  const c = cellAt(md, t, row, col);
  const n = c.text.split(find).length - 1;
  if (n === 0) throw new Error(`find text not in cell r${row} c${col}: ${JSON.stringify(find)} / cell=${JSON.stringify(c.text.slice(0, 200))}`);
  return { md: md.slice(0, c.cStart) + c.text.replace(find, replace) + md.slice(c.cEnd), count: n };
}

export function getCell(md, ordinal, nested, row, col) {
  const t = resolveTable(md, ordinal, nested);
  return cellAt(md, t, row, col).text;
}
