// Compare kordoc's reading of each source vs its reading of the patched output (lines changed outside edits).
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { WORK } from './run.mjs';

const pairs = [['A.src.md', 'A.back.A.hwp.md'], ['B.src.md', 'B.back.B.hwp.md'], ['C.src.md', 'C.back.C.hwpx.md'],
  ['D1.src.md', 'D1.back.D1.hwp.md'], ['D2.src.md', 'D2.back.D2.hwp.md'], ['E.src.md', 'E.back.E.hwp.md']];
for (const [a, b] of pairs) {
  const x = readFileSync(join(WORK, a), 'utf8').split('\n'), y = readFileSync(join(WORK, b), 'utf8').split('\n');
  const changed = [];
  for (let i = 0; i < Math.max(x.length, y.length); i++) if (x[i] !== y[i]) changed.push(i + 1);
  console.log(a, 'lines', x.length, '->', y.length, 'changed lines', changed.length, changed.slice(0, 30).join(','));
}
const c = readFileSync(join(WORK, 'C.back.C.hwpx.md'), 'utf8');
const filled = c.split('〔비공개 값〕').length - 1;
console.log('C: "□ 업체명:" filled', filled, 'left as-is', c.split('□ 업체명:').length - 1 - filled);
console.log('C: "■ 동의" count', c.split('■ 동의').length - 1, '"□ 동의 / □ 거부" left', c.split('□ 동의 / □ 거부').length - 1);
const b = readFileSync(join(WORK, 'B.back.B.hwp.md'), 'utf8');
console.log('B: issuer block intact', b.includes('위 사실을 증명함.<br>2026년 12월 일'), b.includes('발급부서:</td><td colspan="5">담당자 : (전화번호: )'));
console.log('B: 구분 cell', /소프트웨어개발 \( O \)<br>유지관리ㆍ운영위탁\( \)<br>컨설팅 \( \)<br>기타 \( \)/.test(b));
const d2 = readFileSync(join(WORK, 'D2.back.D2.hwp.md'), 'utf8');
console.log('D2 in-place: new value count', d2.split('〔비공개 값: 바꾼 뒤〕').length - 1, 'old value left', d2.split('〔비공개 값: 바꾸기 전〕').length - 1, '☑ 앱·웹', d2.includes('☑ 앱·웹'));
