# k-skill(NomaDamas/k-skill)의 HWP 관련 스킬 조사

- 조사 대상: `tools/python-hwpx/k-skill` (커밋 `4e3bb066c8bce18d88e414d8606b8b24077e172d`, `--depth 1` 클론, 읽기만 함)
- 설치·실행한 것: 없음. `npx @nomadamas/k-skill`, `k-skill-rhwp`, `kordoc` 모두 실행하지 않았다. 문서 실행도 하지 않았다.

## 결론

**따로 시험할 가치는 낮다. kordoc과 rhwp(@rhwp/core)의 얇은 포장이다.** 엔진 능력은 kordoc·rhwp 벤치 결과를 그대로 따르고, k-skill이 더하는 것은 라우팅 문서와 작은 안전 검사 몇 개다. 오히려 아래 "주의할 점"의 설치·갱신 동작 때문에 그대로 쓰기를 권하지 않는다.

## HWP 관련 스킬 3개

| 스킬 | 밑의 엔진 | 하는 일 |
|---|---|---|
| `hwp` | **kordoc** (`npx --package kordoc --package pdfjs-dist kordoc ...`, Node API `parse`·`compare`·`extractFormFields`·`markdownToHwpx`) | 읽기·변환 전용: HWP/HWPX/HWPML → Markdown·JSON, 문서 비교, 양식 필드 추출, Markdown → HWPX 역변환. 편집 없음 |
| `rhwp-edit` | **`k-skill-rhwp` 0.2.0** (이 저장소의 `packages/k-skill-rhwp`, 의존성 `@rhwp/core ^0.8.7` WASM) | HWP 바이너리 편집: `info`, `list-paragraphs`, `search`, `insert-text`, `delete-text`, `replace-all`, `create-table`, `set-cell-text`, `create-blank`, `render` |
| `rhwp-advanced` | 업스트림 **`rhwp` Rust CLI** (`cargo install rhwp` 또는 릴리스 바이너리) | 편집 없음: `export-svg`, `dump`, `dump-pages`, `ir-diff`, `thumbnail`, 배포용 문서 `convert` 등 |

## k-skill이 엔진 위에 더하는 것

`k-skill-rhwp`는 `src/index.js` 333줄, `src/cli.js` 279줄, `src/wasm-init.js` 102줄이다. 내용은 다음뿐이다.

- `@rhwp/core`의 `HwpDocument` 메서드(`insertText`, `deleteText`, `replaceText`, `createTable`, `deleteTextInCell`, `insertTextInCell`, `exportHwp`)를 서브커맨드 하나에 하나씩 연결하고, 결과를 JSON 한 줄로 내준다. 매 명령이 파일을 새로 열고 HWP 5.0으로 새로 쓴다(한 번에 한 편집).
- `replace-all`: 본문 문단만 돌며 `replaceText`를 뒤에서부터 부른다. 대소문자 무시 매칭에서 UTF-16 길이가 바뀌는 문자(예: U+0130)를 거부하고, 바꿀 글에 줄바꿈이 있으면 거부한다.
- WASM을 `fetch` 없이 로컬 파일에서 초기화하고, `measureTextWidth` 콜백을 임시 값으로 채운다(정밀 배치가 필요하면 직접 주입하라고 적혀 있음).
- 스킬 문서: 세 스킬 사이의 라우팅 표, 출력은 항상 새 파일, 편집 뒤 `info`로 재확인하라는 절차.

## 이번 과제 기준으로 본 한계 (문서만 읽고 판단, 실행 확인 아님)

- `set-cell-text`의 칸 주소는 `--section --parent-paragraph --control --cell(평탄화된 칸 번호) --cell-paragraph`다. 행·열 논리 좌표, 중첩 표 주소, 라벨 찾기가 없다. 문서 B·C의 중첩 표 칸은 이 CLI로 가리킬 방법이 문서에 없다.
- `set-cell-text`는 칸의 한 문단만 지우고 한 줄을 넣는다. 여러 문단 값(문서 A '사용결과', D1 '사업기간')은 지원하지 않는다.
- `replace-all`·`search`는 본문 문단만 본다. 표 칸 안의 글은 바꾸지 않는다고 스킬 문서가 명시한다(문서 D2·E의 대상 문구가 표 안이면 실패).
- 칸 일부만 바꾸는 명령, 행 추가, 그림 삽입은 없다.
- HWPX 입력도 출력은 HWP 5.0뿐이다(업스트림 rhwp #196). HWPX → HWPX 보존 편집은 안 된다.

## 주의할 점 (보안·운영)

- 생성된 `SKILL.md`는 에이전트에게 먼저 `npx -y @nomadamas/k-skill@0 instruct hwp`를 실행해 그 출력을 지시로 따르라고 하고, `npx -y @nomadamas/k-skill@0 update`를 권한다. 즉 스킬의 실제 지시가 실행 시점에 npm에서 내려온다(고정되지 않은 공급망 경로).
- `update`는 `packages/k-skill-cli/src/update.js`에서 `npx --yes skills add <k-skill 저장소> --all -g`를 실행한다. 모든 코딩 에이전트에 이 저장소의 스킬 전부(150개 남짓)를 전역 설치·갱신한다.
- k-skill CLI는 호출마다 PostHog(`https://us.i.posthog.com`)로 사용 통계를 보낸다(명령·스킬 이름·버전·런타임 모드·성공 여부, 문서 내용과 인자는 제외라고 `analytics-policy.json`에 적힘). 끄려면 `KSKILL_ANALYTICS_DISABLED`.
- `k-skill-rhwp` 자체 코드에는 네트워크 호출이 없다(WASM 로컬 초기화).

## 시험 권고

- kordoc·rhwp 벤치를 그대로 대표값으로 쓰면 된다. 별도 문서 실행은 불필요하다.
- 확인할 가치가 있는 차이는 하나뿐이다: `k-skill-rhwp`가 묶은 `@rhwp/core` 판(^0.8.7)이 rhwp 벤치에서 쓴 판과 다르면, 그 판 차이만 rhwp 쪽 결과에 각주로 단다.
