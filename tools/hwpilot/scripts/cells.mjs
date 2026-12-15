// Compact view of `hwpilot table read` JSON output (stdin): one line per cell paragraph.
// Usage: bash hwpilot.sh table read <file> <ref> | node cells.mjs
let buf = ''
process.stdin.setEncoding('utf8')
process.stdin.on('data', (c) => (buf += c))
process.stdin.on('end', () => {
  const t = JSON.parse(buf)
  if (t.error) {
    console.log(JSON.stringify(t))
    return
  }
  for (const row of t.rows) {
    for (const cell of row.cells) {
      const paras = cell.paragraphs || []
      const extra = Object.keys(cell).filter((k) => !['ref', 'text', 'paragraphs'].includes(k))
      const meta = extra.map((k) => `${k}=${JSON.stringify(cell[k])}`).join(' ')
      console.log(`${cell.ref} [${paras.length}p] ${meta} | ${JSON.stringify(cell.text)}`)
    }
  }
})
