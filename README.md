# HWP/HWPX 에이전트 도구 실사용 비교 (2026-12-14)

실제 VEM(주식회사 비바엘모멘토) 양식 6종에 같은 편집 과제를 주고, 결과물을 한글 2024에서 열어 판정한 기록이다.
판정 기준은 도구나 에이전트의 자체 보고가 아니라 한글에서 연 결과다.

- 과제 명세: `tasks/tasks.json`(연산 60개, 이 저장소에서는 값을 가렸다), 공통 규칙 `tasks/TASKS.md`
- 판정 도구: `harness/verify.py`(한글로 열기, 경고 창 감지, 한글이 본 내용으로 칸별 대조, 쪽 이미지 비교)
- 도구별 보고: `outputs/<도구>/report.json`, 판정 원본: `outputs/<도구>/verify/*.json`(칸 내용은 뺐다)

> 이 저장소에는 시험에 쓴 문서, 도구가 만든 결과 문서, 쪽 비교 이미지가 없다. 실제 업무 문서라 공개하지 않는다.
> 본문에 나오는 `inputs/`, `outputs/<도구>/*.hwp`, `outputs/_control/`, `renders/`, `tools/*/work/`, `tools/rhwp-cli/`, `node_modules/` 경로는 비공개 원본 폴더 기준이며 여기에는 없다. 시험한 도구의 저장소 사본도 넣지 않았다.
> 과제 값과 스크립트·보고서 안의 회사 정보는 가렸다(`〔비공개 값〕`, `<BENCH>` 등). 회사명은 이 README에만 밝혔다. 그래서 스크립트는 그대로는 돌지 않는다.
> 판정은 2026-12-14 시점의 특정 버전과 문서 6종에 한정된다. 각 도구의 일반적인 품질 평가가 아니다.

## 저장소 구성

| 경로 | 내용 |
|---|---|
| `harness/` | 판정 도구. 한글에서 열기, 경고 창 감지, 칸별 대조, 쪽 이미지 비교 |
| `tasks/` | 과제 명세(값은 가림)와 도구 실행 공통 규칙 |
| `tools/<도구>/scripts/` | 도구마다 실제로 돌린 실행 스크립트 |
| `outputs/<도구>/report.json` | 도구를 돌린 쪽의 보고(설치, 네트워크 점검, 연산별 결과) |
| `outputs/<도구>/verify/*.json` | 한글에서 연 판정 결과(숫자와 칸 라벨만) |
| `outputs/summary.json` | 판정 결과를 기계적으로 모은 표 |

## 1. 결론

1. 현행 파이프라인(rhwp로 칸 채우기 → 한글 자동화로 마감)을 이기는 단일 도구는 없다. 구조는 유지하고 부품을 바꾼다. 첫 실행에서 여섯 문서를 전부 ○로 끝낸 것은 한글 자동화(pyhwpx)뿐이다. rhwp는 C를 `--keep-style`로 다시 돌린 것까지 치면 여섯 문서가 ○다(A 줄바꿈, D1 새 행의 차이는 남는다).
2. 바꿀 것 세 가지: rhwp는 0.9.2 CLI로 올린다(행 추가·병합·표 속성·문단 정렬까지 되고, 저장본 12개가 한글 2024에서 전부 경고 없이 열렸다). HWPX 양식은 python-hwpx로 채운다. 읽기는 kordoc을 쓴다.
3. hwpilot(devxoul), hwp-mcp, hwpx-mcp, hwpx-skill, hwpxskill, k-skill은 채택하지 않는다. hwpilot.com은 공개 웹 페이지만 읽었고 MCP는 호출하지 않았다. 같은 일이 로컬에서 되므로 문서를 보낼 이유가 없다.

이 결론은 VEM 문서 6종(HWPX는 1종)에서 나온 것이다. HWPX 추천은 문서 C 하나에 근거하므로 다른 양식에서는 결과물을 한글에서 다시 확인한다.

### 단계별 추천

| 단계 | 쓸 도구 | 이유 | 주의 |
|---|---|---|---|
| 읽기 | kordoc 4.25.86 (`kordoc <파일> --keep-layout-tables --keep-empty-cols`) | 0.5~1.5초에 Markdown, 병합·중첩 표 구조가 맞게 나온다. 에이전트가 양식을 이해하기에 좋다(다른 도구와 품질을 수치로 비교하지는 않았다). | 연속 공백을 하나로 줄이고 빈 문단을 버린다. 읽은 글을 찾기 문자열로 쓰지 않는다. 칸 좌표는 `rhwp export-tables --json`으로 얻는다. |
| 칸 채우기 (HWP) | rhwp 0.9.2 CLI | HWP 5개 문서의 37개 연산이 전부 정확, 경고 창 0, 손대지 않은 쪽 픽셀 동일. 중첩 표를 `--table 0/0,0/0`로 바로 가리킨다. | `set-cell`에는 `--keep-style`을 붙인다(없으면 검정 보통 글씨로 바뀐다). 줄바꿈이 든 값은 `set-cell`이 거부한다. rhwp가 저장한 줄바꿈이 한글과 다를 수 있다(4절 나). 긴 글 칸은 한글에서 열어 확인하고, 어긋나면 pyhwpx로 치거나 python-hwpx로 채운다. |
| 칸 채우기 (HWPX) | python-hwpx 7.3.1 | ZIP 13개 항목 중 `section0.xml`만 바뀌고, 한글이 줄바꿈을 다시 계산하므로 한글에서 직접 친 것과 가장 가깝다. 칸 일부 바꾸기·중첩 표·서식 유지가 공개 API로 된다. | HWP 입력도 자체 읽기로 열 수 있지만 결과는 HWPX로 낸다(5개 문서에서 변환 누락 0건, 쪽수는 한글 입력본과 같고 A만 표 넘침을 고쳐 2쪽). 제출 형식이 HWP면 마지막에 한글에서 HWP로 저장한다. HWP 직접 쓰기는 실험 기능이다(5개 문서에서는 모두 정상). |
| 구조 변경 | 표 행 추가·병합·표 속성·문단 정렬: 채우기 도구에서 같이 처리. 칸 안 그림·본문 문단 편집·그 밖의 것: pyhwpx | rhwp `insert-row`+`merge-cells`, `set-table-props`, `apply-para-format-in-cell`과 python-hwpx `insert_rows`, `fix_page_overflow`가 한글에서 확인됐다. | 두 도구 모두 행을 아래로 넣으면 세로 병합이 늘지 않는다. rhwp는 `merge-cells`를 한 번 더, python-hwpx는 `side='above'`를 쓴다. rhwp는 칸 안 그림을 못 넣는다(떠 있는 그림만). |
| 최종 PDF | 한글(pyhwpx) | 쪽 나눔과 줄바꿈의 기준이 한글이다. rhwp는 문서 E를 11쪽으로 센다(한글 10쪽). | 문서에 저장된 인쇄 설정(모아 찍기)이 PDF에 반영된다. 쪽 확인은 `CreatePageImage`로 한다. |

## 2. 매트릭스 (한글 2024에서 연 결과)

○ 경고 창 없이 열리고, 과제 연산이 전부 맞고, 다른 곳이 바뀌지 않았고, 파일 형식이 그대로다.
△ 열리지만 일부만 됐거나, 다른 곳이나 채운 칸의 서식이 바뀌었거나, 파일 형식이 바뀌었거나(중간에 다른 형식을 거친 것 포함), 값의 공백이 깨졌다.
× 한글에서 안 열리거나, 연산이 하나도 반영되지 않았다. – 시험하지 않았다.

| 도구 | A 결과보고서 (HWP, 6) | B 실적증명서 (HWP, 중첩 표, 18) | C 제안요청서 (HWPX 103쪽, 22) | D1 실적 총괄표 (HWP, 행 추가, 10) | D2 이력사항 (HWP, 2) | E 사업계획서 (HWP 9.9MB, 1) |
|---|---|---|---|---|---|---|
| pyhwpx 1.7.2 (기준선, 한글 자동화) | ○ 6/6 | ○ 18/18 | ○ 22/22, 바뀐 쪽 5개뿐 | ○ 10/10, 병합 포함 | ○ 2/2 | ○ 1/1 |
| rhwp 0.9.2 CLI | ○ 6/6. 긴 칸 줄바꿈 위치가 한글과 다름 | ○ 18/18. 한글 입력본과 픽셀 동일 | △→○ 첫 실행은 22/22이나 4칸이 굵게→보통(`--keep-style` 누락). 옵션을 붙인 재실행본은 ○(22/22, 서식 바뀐 칸 0, 경고 창 0) | ○ 10/10. 새 행 '연 번' 칸 정렬과 그 아래 가로줄(110dpi에서 1→2px)이 한글 입력본과 다름 | ○ 2/2. 픽셀 동일 | ○ 1/1. 픽셀 동일 |
| hwp-mcp 0.4.0 (rhwp 0.9.1 포장) | ○ 6/6. 줄바꿈 다름 | △ 결과물은 18/18이나 HWP→HWPX→HWP 변환을 거친 것. 직접 편집은 1/18 | ○ 22/22 | ○ 10/10. 새 행 '연 번' 칸 정렬과 그 아래 가로줄이 다름(rhwp와 같음) | ○ 2/2. 픽셀 동일 | ○ 1/1. 픽셀 동일 |
| kordoc 4.25.86 (`patch`) | △ 6/6이나 줄머리 공백 12곳·빈 줄 2개 빠짐 | ○ 18/18 | △ 22/22이나 전화번호가 탭 뒤로 들어가고 공백 1곳 다름 | △ 8/10. HWP 행 추가 미지원 | △ 1/2. 범위 태그 문단 건너뜀 | ○ 1/1. 픽셀 동일 |
| hwpilot 0.1.0 (devxoul) | × 한글에서 "파일이 손상되었습니다" | × 0/18. 저장 자체가 안 됨 | △ 14/22. 중첩 표 못 봄, 대상 밖 번호의 마침표 2곳이 지워짐(쪽 2개) | △ 2/10. 빈 칸 쓰기·행 추가 불가 | ○ 2/2. 픽셀 동일 | × 0/1. 7MB 넘는 HWP 저장 불가 |
| python-hwpx 7.3.1 | △ 6/6, 결과가 HWPX. 저장 경고를 보고 `fix_page_overflow()`로 고쳐 2쪽 | △ 18/18, 결과가 HWPX | ○ 22/22. 한글 입력본과 다른 쪽은 103쪽 하나(네 도구 공통, 기준본 쪽의 글자 간격 차이) | △ 10/10, 결과가 HWPX. 픽셀 동일 | △ 2/2, 결과가 HWPX. 픽셀 동일 | △ 1/1, 결과가 HWPX(19.9MB). 픽셀 동일 |
| hwpx-mcp 0.3.7 (Dayoooun) | – | – | △ 15/22. 표 102 칸 안의 중첩 표 2개가 통째로 사라짐(대상 밖 64칸) | – | – | – |
| hwpx-skill 1.19.0 (jkf87) | – | – | △ 20/22. 칸 안 부분 바꾸기 없음, 연락처 칸의 "FAX:" 글자가 사라짐 | – | – | – |
| hwpxskill cb5f25b (Canine89) | – | – | △ 19/22. "PM"을 다른 칸에 씀(경고 없음), "FAX:" 글자가 사라짐 | – | – | – |

괄호 안 숫자는 과제 연산 수다. E는 전문 읽기 1건이 따로 있다(3절). "픽셀 동일"은 같은 편집을 한글에서 직접 친 결과(pyhwpx)와 모든 쪽이 같다는 뜻이다.
추가 3종(hwpx-mcp, hwpx-skill, hwpxskill)은 HWPX 전용이라 C만 시험했다.

표를 읽을 때의 단서:
- rhwp·hwp-mcp의 D1은 ○로 뒀다. 과제 연산과 칸 서식 검사는 모두 통과했고, 새 행 아래 가로줄 차이는 원인(테두리 굵기인지 위치 차이인지)을 확인하지 못했다.
- 판정 원본에서 pyhwpx와 python-hwpx의 D1에 "서식 달라진 칸 1"이 찍혀 있는데, 판정 도구가 새로 넣은 행의 칸을 원본의 '계' 행 칸과 비교해서 생긴 값이다. 결함이 아니다.
- hwp-mcp와 python-hwpx의 A에 찍힌 "공백 차이 1건"은 선택 과제로 넣은 그림 문단이다. 결함이 아니다.
- `harness/summarize.py`가 찍는 표는 기계적 등급이라 이 문서보다 느슨하다(공백 차이, 칸 서식 변화, 형식 경유를 보지 않는다). rhwp C(첫 실행), hwp-mcp B, kordoc A, kordoc C 네 칸은 위 기준에 따라 손으로 △로 내렸다.

쪽수는 모든 도구가 같았다: B 1, C 103, D1 1, D2 2쪽 유지. A는 빈 양식 1쪽이 칸을 채우면 3쪽이 되고(4절 함정 가) 표 속성을 고친 결과는 2쪽이다(`A_plus.hwp`, python-hwpx). E는 한글에서 직접 쳐도 문단이 길어져 11쪽이 된다.
열 때 경고·복구 창이 뜬 것은 hwpilot의 A 하나다(`renders/hwpilot/A/dialogs/`). 판정 도구가 경고 창을 잡는지는 일부러 깨뜨린 파일 3개로 확인했다(`outputs/_control/`).

### 보조 결과 (같은 판정 도구)

| 파일 | 결과 |
|---|---|
| python-hwpx 실험 HWP 쓰기 (`outputs/python-hwpx/alt/*_exphwp.hwp`) | A·B·D1·D2·E 5개 모두 경고 없이 열리고 연산 전부 정확, 그림 22개 유지. D1·D2·E는 한글 입력본과 픽셀 동일 |
| kordoc 대체본 (`alt/D1_rewrite.hwpx`, `alt/D2_rewrite.hwpx`) | 연산은 들어갔지만 문서를 새로 써서 D1 1→2쪽, D2 2→6쪽으로 틀이 무너짐. 쓸 수 없음 |
| kordoc `fill_form` (라벨로 채우기, `alt/A_fillform.hwpx`, `alt/B_fillform.hwpx`) | A 6/6, B 17/18(칸 일부 바꾸기 불가). HWP를 넣어도 HWPX로 나옴 |
| rhwp MCP (`outputs/rhwp/A_mcp.hwp`) | CLI 결과와 같음. 단 MCP 치환에는 "몇 번째 것만" 인자가 없고 모르는 인자를 조용히 무시해 전부 바뀐다 |
| rhwp 표 속성·정렬 (`outputs/rhwp/A_plus.hwp`) | "글자처럼 취급" 해제 + 양쪽 정렬이 한글에서 반영됨. 표가 쪽을 넘어 2쪽 |
| rhwp `--keep-style` 재실행 (`outputs/rhwp/C_keepstyle.hwpx`) | 한글에서 경고 없이 열림(12/15 추가 검사). 103쪽 유지, 22/22, 대상 밖 변화 0, 서식 바뀐 칸 0(4칸 굵게 유지). 바뀐 쪽은 pyhwpx와 같은 5개, 한글 입력본과 다른 쪽은 91·103쪽으로 hwp-mcp의 C와 같다 |
| 줄 배치 정보 지우기 실험 (`outputs/_experiments/`) | A: 한글 입력본과 픽셀 동일해짐. D1: 지운 뒤에도 1쪽 다름(새 행의 정렬·가로줄 차이라 줄 배치와 무관). C: 손대지 않은 40쪽이 달라짐(4절 나) |
| rhwp 문단 나누기·넣기 (`regress_split.hwp`, `regress_insertpara.hwp`) | 경고 없이 열림. 10월의 앞 문단 줄바꿈 훼손·내어쓰기 소실은 재현되지 않음 |
| hwp-mcp 직접 편집 (`alt/B_direct.hwp`) | 1/18. 단독 도구로는 중첩 표 칸을 가리키지 못함 |

## 3. 시간

도구 실행 시간(초, 에이전트가 잰 도구 호출 합계. 탐색·시행착오 제외).

| 도구 | A | B | C | D1 | D2 | E | 설치 |
|---|---|---|---|---|---|---|---|
| pyhwpx (편집만) | 1.7 | 3.9 | 27.3 | 2.3 | 3.0 | 0.8 | 설치돼 있음 |
| rhwp CLI | 2.1 | 1.8 | 28.3 (재실행 13.1) | 1.5 | 0.3 | 0.4 | 릴리스 zip 풀기 |
| hwp-mcp | 1.6 | 0.5 | 4.5 | 0.4 | 0.2 | 0.5 | 17초(엔진 내려받기 포함) |
| kordoc | 2.7 | 2.4 | 4.5 | 5.1 | 2.8 | 3.5 | 17.7초 |
| python-hwpx | 0.6 | 0.6 | 6.7 | 1.3 | 0.7 | 2.2 | 10초 |
| hwpilot | 20.4 | 50.3 | 60.9 | 20.8 | 14.4 | 7.9 | 24초 |

pyhwpx 행은 편집 시간만이다(열기 0.8~1.2초, 저장 0.1~1.3초, 한글 시작 시간은 따로 든다). 다른 도구는 열기와 저장을 포함한다.
rhwp CLI는 명령마다 파일을 통째로 다시 읽고 써서 큰 문서에서 느리다(C: 72번 호출, 호출당 0.4~0.8초). A는 줄바꿈 거부 때문에 49번 호출이다.
python-hwpx의 C 6.7초 중 6.3초는 저장이다(스스로 돌리는 검증 포함). hwpilot은 명령마다 시작에 약 2.4초가 든다.

E 전문 읽기: rhwp `export-text` 0.26초(9,335자), hwp-mcp 0.32초, python-hwpx 0.60초(9,131자), kordoc 0.62~1.5초(Markdown 13,631자), hwpilot 2.98초.

## 4. 양식과 도구의 함정

가. 문서 A의 표는 "글자처럼 취급"이라 쪽을 넘지 못한다. 칸만 채우면 표가 2쪽으로 밀리고 아래가 잘린다(어느 도구로 채워도 같다).
사람이 만든 완성본은 표 속성을 바꾼 것이다. 고치는 방법: pyhwpx `TreatAsChar=0`, rhwp `set-table-props --props '{"treatAsChar":false}'`, python-hwpx `doc.tables.fix_page_overflow()`(저장 때 경고로 알려 준다).

나. rhwp(와 그것을 쓰는 hwp-mcp)가 고친 문단은 rhwp가 계산한 줄바꿈이 파일에 저장되고, 한글은 열 때 그것을 그대로 쓴다.
그래서 줄이 끊기는 자리가 한글에서 친 것과 다를 수 있다. 문서 A의 긴 칸 2개(사용목적, 사용결과)에서 확인했고(`renders/_compare/A_p002.png`), D1과 E의 여러 줄 문단은 한글 입력본과 같았다. rhwp에는 이 저장값을 비우는 옵션이 없다.
kordoc과 python-hwpx는 고친 문단의 줄 배치 정보만 스스로 지워 한글이 그 문단을 다시 계산하게 한다. python-hwpx는 D1과 C에서 한글 입력본과 같은 것을 확인했다. kordoc은 A의 사용목적 칸에서 같은 줄바꿈이 보였지만(`renders/_compare/A_p002.png`), 다른 결과는 공백 결함이 섞여 있어 쪽 단위로 비교하지 못했다.
문서 전체의 줄 배치 정보를 지우고 한글에서 다시 여는 실험(`harness/strip_lineseg.py`)은 A에서는 한글 입력본과 픽셀 동일해졌지만, C에서는 손대지 않은 40쪽이 달라졌다(원본에 저장된 줄 배치와 한글이 새로 계산한 줄 배치가 다르다). 문서 전체를 지우는 방식은 쓰지 않는다. 고친 문단만 지우는 방식은 시험하지 않았다.
실무 기준: rhwp로 채운 뒤 긴 글 칸은 한글에서 열어 줄바꿈을 확인한다. 어긋나면 그 칸은 pyhwpx로 치거나 python-hwpx로 채운다.

다. rhwp `set-cell`은 기본값이 "검정 보통 글씨로 기록"이다. 빈 칸의 글자 모양(굵게, 색)을 지키려면 `--keep-style`을 붙인다. MCP 단독 도구 `hwp_set_cell`에는 이 옵션이 없고 넣어도 조용히 무시한다.

라. rhwp `set-cell`은 칸에 문단이 여러 개 있으면 나머지를 빈 문단으로 남긴다. `export-tables`에는 안 보이고 `dump`에만 보인다.
`set-table-props`는 모르는 키를 조용히 무시한다. 바꾼 뒤 `dump`로 확인한다.

마. 문서 D1의 빈 행은 견본 행과 문단 정렬이 다르다(견본은 가운데, 빈 칸은 양쪽). 그대로 채우면 견본과 어긋나 보이므로 정렬을 맞춰야 한다.

바. pyhwpx 쪽 함정(이번에 새로 확인한 것)
- `Hwp.__del__`이 `CoUninitialize()`를 부른다. 한 프로세스에서 한글을 두 번째로 띄우면 "개체가 서버에 연결되지 않았습니다"가 난다. 끝낼 때 객체 참조를 지우고 `gc.collect()`를 부른다(`harness/hwpsess.py`).
- `find_replace_all`은 기본값 `SeveralWords=1`이라 쉼표를 구분자로 본다. `SeveralWords=0`을 준다.
- `get_into_nth_table`은 중첩 표까지 센다. `TableRightCell`은 세로로 병합된 칸을 행마다 다시 지난다(`tools/pyhwpx/run.py`의 `hangul_table_index`, `walk_steps`).
- 첫 글자가 표인 문서는 그 표가 선택된 채 열려서 `CreatePageImage`가 표만 그린다. `Cancel` 뒤 `MovePos(2)`를 먼저 한다.
- PDF 저장은 문서의 인쇄 설정을 따른다(E는 모아 찍기로 3쪽이 됐다). 쪽 비교에는 `CreatePageImage`를 쓴다.
- `TableInsertLowerRow`로 넣은 행은 왼쪽 세로 병합에 들어가지 않는다. 블록 선택 뒤 `TableMergeCell`을 해야 한다.
- `SetMessageBoxMode(0x2FFF1)`은 경고 창을 자동으로 넘긴다. 열림 검사는 이 모드를 끄고 창을 직접 세야 한다.

## 5. 도구별 판정

### rhwp 0.9.2 (edwardkim/rhwp, 릴리스 실행 파일) — 채택(HWP 칸 채우기, 간단한 구조 변경)
- 한글에서 연 rhwp 0.9.2 저장본 12개(HWP 10, HWPX 2)가 모두 경고 없이 열렸다. hwp-mcp를 거친 rhwp 0.9.1 저장본 7개도 같다. "수정 저장본이 한글 2024에서 안 열린다"(#7899)는 재현되지 않았다.
- 남은 단서: 줄바꿈 차이는 A에서만 확인됐다. C는 `--keep-style` 재실행본 기준으로 91쪽 연락처 칸의 "FAX:" 위치만 한글 입력본과 다르다(7절). D1의 새 행은 '연 번' 칸 정렬(가운데, 견본 행과 같음)과 그 아래 가로줄 굵기(110dpi에서 1→2px, 원인 미확인)가 한글 입력본과 다르다.
- 10월에 본 `split-paragraph`·`insert-paragraph` 문제도 재현되지 않았다. 다만 rhwp 자체 쪽수 계산은 E에서 한글과 다르다(11쪽 대 10쪽). 쪽수 판단에 rhwp를 쓰지 않는다.
- 칸 좌표가 `export-tables` 덤프와 같고 출력이 JSON이다. 명령이 약 190개로 많고, 오류는 `--json`을 줘도 한국어 문장으로 나온다(종료 코드 2).
- 칸 안 부분 바꾸기 명령이 없다. `search`로 몇 번째 일치인지 찾아 `replace-text --occurrence N`을 쓴다.
- 실행 파일에 HTTP 클라이언트가 들어 있다. 용도는 렌더용 웹폰트 내려받기이며 `RHWP_WEBFONT_OFFLINE=1`로 끈다. 이번 실행은 전부 끈 상태였고 렌더는 하지 않았다.

### python-hwpx 7.3.1 (airmang, PyPI) — 채택(HWPX 칸 채우기)
- C에서 `section0.xml`만 바뀌었고 나머지 12개 항목은 압축 바이트까지 같았다. 저장 등급을 `save(mode='patch', fallback='error')`로 강제할 수 있다.
- 주소가 과제 좌표와 1:1이다: `doc.tables.all[i].cell(r, c).tables[k]`. 칸 일부 바꾸기는 `paragraph.replace_range`, 문서 전체 치환은 `doc.text.replace(..., everywhere=True)`.
- 순수 파이썬이고 의존성은 lxml 하나, 네트워크 코드가 없다.
- HWP 입력은 자체 읽기로 열어 HWPX로 낸다(변환 누락 0건, 쪽수는 한글 입력본과 같고 A만 표 넘침을 고쳐 2쪽). 제출 형식이 HWP여야 하면 마지막에 한글에서 HWP로 저장한다.
- 7.0에서 이름이 많이 바뀌어 옛 예제가 맞지 않는다. E 결과는 그림을 압축하지 않아 원본의 두 배(19.9MB)다.
- hwpx-plugins(스킬 묶음)는 설치하지 않았다. 스킬이 고정한 엔진은 7.0.3이고, MCP 서버를 `uv run`으로 띄우며 첫 실행에 패키지를 받는다.

### kordoc 4.25.86 (chrisryugj, npm) — 채택(읽기 전용)
- 읽기 결과가 가장 쓰기 좋았다(구조가 맞는 Markdown). 쓰기(`patch`)는 서식과 줄바꿈 재계산은 좋지만 공백이 깨진다: 줄머리 공백과 빈 줄이 빠지고, 탭이 든 칸에서 값이 탭 뒤로 들어간다.
- HWP에서는 행 추가가 안 되고, 범위 태그가 든 문단은 건너뛴다. 이때 만들어 주는 대체본(`.rewrite.hwpx`)은 문서를 새로 쓴 것이라 틀이 무너진다.
- 오류 메시지는 좋다(`patch --json`이 적용·건너뜀을 한국어 이유와 함께 알려 준다).
- 윈도우에서는 한글을 COM으로 띄우는 경로가 있다. `KORDOC_NO_HANCOM=1`, `KORDOC_OFFLINE=1`을 걸고 쓴다. `kordoc setup`은 Claude Desktop 등의 설정 파일을 고치므로 실행하지 않는다.

### hwp-mcp 0.4.0 (treesoop, GitHub main@781fc3f) — 채택 안 함
- 편집 엔진이 rhwp 0.9.1 실행 파일이다. rhwp를 직접 쓰는 것보다 나은 점이 없고 층이 하나 더 생긴다.
- npm에 올라간 0.3.0에는 HWP 편집이 없다. GitHub판은 처음 켤 때 rhwp를 내려받는데, 윈도우에서는 Git의 tar가 zip을 못 풀어 실패하고 서버는 경고 없이 도구 36개로 떠 있다.
- 기본 도구 51개에는 칸 채우기·치환·행 추가가 없어 full(220개)을 켜야 한다. 중첩 표는 단독 도구로 못 가리킨다.

### hwpilot 0.1.0 (devxoul, 7471fdf) — 채택 안 함
- HWP의 빈 칸에 글을 못 넣는다(`Cell not found`). 행 추가·찾아 바꾸기 명령이 없고, 7MB 넘는 HWP는 저장하지 못한다.
- A는 자체 검사를 통과했지만 한글에서는 손상 파일이다. HWPX에서 `table edit`는 문단 번호를 무시하고 칸의 다른 문단을 지운 채 success를 돌려준다.
- README의 `npm install -g hwpilot`은 없는 패키지다. bun 전용이라 Node + tsx로 돌렸다. 마지막 커밋은 2026-04-20이다.

### 추가 3종 — 채택 안 함
- hwpx-mcp 0.3.7: 중첩 표를 읽지도 쓰지도 못한다. 칸 안 치환이 글을 중복시키고, 한글에서 보면 표 102 칸 안의 중첩 표 2개(수행실적 총괄표)가 통째로 사라졌다(대상 밖 64칸).
- hwpx-skill 1.19.0: 중첩 칸은 쓰지만 표 번호가 중첩 표까지 센다. 칸 안 부분 바꾸기가 없고, 탭이 든 연락처 칸에서 "FAX:" 글자와 앞 공백이 사라진다. 20/22로 셋 중에서는 가장 낫다.
- hwpxskill: 중첩 표가 든 표에서 다른 칸에 값을 쓴다(경고 없음). 연락처 칸의 "FAX:"도 사라진다. 글자 수 예산 검사가 빈 칸에 너무 엄격해 기본 실행은 파일을 쓰지 않는다.

### k-skill (NomaDamas) — 시험하지 않음(중복)
- HWP 스킬 3개는 kordoc과 rhwp(`@rhwp/core ^0.8.7`)를 얇게 감싼 것이다. 엔진 결과는 위 두 도구를 따른다.
- 스킬 지시를 실행 시점에 npm에서 받아 오고, 사용 통계를 외부(PostHog)로 보내며, `update`가 모든 에이전트에 스킬 150여 개를 전역 설치한다. 그대로 쓰지 않는다. 상세: `outputs/python-hwpx/k-skill.md`

### hwpilot.com 한글파일럿 — 조사만 함(공개 웹 페이지만 읽음, MCP 호출·로그인·업로드 없음)
- 원격 MCP 서비스다. 문서가 운영사 서버(Vercel·Supabase)에 올라가 지울 때까지 보관되고, AI 앱 쪽으로도 전달된다. 엔진은 rhwp다.
- 요금: 무료(월 10회), 하루 300원, 30일 6,300원, 1년 33,000원. 조직용 요금제는 신규 판매가 중단됐다.
- 암호화·백업·보안 인증·SLA는 공개 문구에서 확인되지 않았다. 회사 문서를 맡길 비밀유지 계약 형태가 없다.
- 엔진이 같은 rhwp이고 로컬에서 같은 일이 되므로 문서를 보낼 이유가 없다.

## 6. 실패 재현 명령

작업 폴더 기준이다. `R=tools/rhwp-cli/rhwp/rhwp.exe`, `export RHWP_WEBFONT_OFFLINE=1`.

```bash
# hwpilot: HWP 빈 칸 쓰기 불가
bash tools/hwpilot/scripts/hwpilot.sh table edit tools/hwpilot/work/A_try.hwp s0.t1.r1.c1 "〔비공개 값〕"
#   -> {"error":"Cell not found for reference: s0.t1.r1.c1"}
# hwpilot: 한글이 저장한 B_blank.hwp를 자체 검사가 거부 -> 모든 쓰기 실패
bash tools/hwpilot/scripts/hwpilot.sh validate inputs/B_blank.hwp
# hwpilot: 문단 번호를 무시하고 칸을 지운 채 success
bash tools/hwpilot/scripts/hwpilot.sh table edit <C_rfp.hwpx 사본> s0.t102.r0.c0.p1 "□ 업체명: (주)비바엘모멘토"
# hwpilot: 큰 HWP 저장 불가 (CFB file too large: requires 154 FAT sectors)
bash tools/hwpilot/scripts/hwpilot.sh edit text <E_plan.hwp 사본> s0.p12 "..."
# hwpilot: 한글에서 안 열리는 A 출력 다시 만들기 / 다시 판정하기
(cd tools/hwpilot/scripts && node run_bench.mjs A) ; python harness/verify.py hwpilot A

# rhwp: set-cell이 줄바꿈·탭을 거부 (exit 2)
$R edit set-cell inputs/A_form.hwp --table 1 --row 5 --col 1 --text $'a\nb' --json
# rhwp: 행을 넣어도 세로 병합이 늘지 않음 -> merge-cells로 보정
$R edit insert-row inputs/D1_summary.hwp --table 0 --row 6 --below -o d.hwp
$R edit merge-cells d.hwp --table 0 --row 1 --col 0 --end-row 7 --end-col 0 -o d2.hwp
# rhwp: --keep-style 없이 채우면 굵은 글씨가 보통으로 (C 표 100)
$R edit set-cell inputs/C_rfp.hwpx --table 100 --row 0 --col 1 --text "(주)비바엘모멘토" -o c.hwpx --json
# rhwp: 칸 안의 그림 삽입 불가(떠 있는 그림만) -> outputs/rhwp/A_image_float.hwp

# kordoc: HWP 행 추가 미지원, 범위 태그 문단 건너뜀
node tools/kordoc/scripts/run_cli.mjs D1 full
node tools/kordoc/node_modules/kordoc/dist/cli.js patch tools/kordoc/work/D2_career.hwp tools/kordoc/work/D2.edited.md -o d2.hwp --json
# kordoc: fill로 HWP 저장 불가(@rhwp/core 필요)
node tools/kordoc/node_modules/kordoc/dist/cli.js fill tools/kordoc/work/A_form.hwp -j tools/kordoc/scripts/A_fill_fields.json -o x.hwp

# hwp-mcp: 윈도우에서 엔진 내려받기 실패(도구 36개만 뜸) / 중첩 표 칸 지정 불가 / 줄바꿈 거부
(cd tools/hwp-mcp && node scripts/01_engine_and_tools.mjs)
(cd tools/hwp-mcp && node scripts/02_probe.mjs full hwp_set_cell '{"path":"<절대경로>/B_blank.hwp","table":0,"row":0,"col":2,"text":"x","dryRun":true}')
(cd tools/hwp-mcp && node scripts/02_probe.mjs full hwp_set_cell '{"path":"<절대경로>/A_form.hwp","table":1,"row":5,"col":1,"text":"a\nb","dryRun":true}')

# 추가 3종
(cd tools/extras/hwpx-mcp && node scripts/call1.mjs work/s2.json work/s2.out.json)      # 중첩 표에 닿지 못함
(cd tools/extras/hwpxskill && .venv/Scripts/python.exe -I scripts_bench/run_edit.py <절대경로>/C.hwpx)  # 예산 검사로 중단
```

다시 판정하기: `python harness/verify.py <도구> <문서> [<파일>]`, 전체 표: `python harness/summarize.py`.
한글 작업은 한 번에 하나만 돌린다(자기가 띄운 Hwp.exe를 실행 전후 PID 차이로 찾기 때문이다).

## 7. 시험 조건

- 환경: Windows 11, 한글 2024(Office 2024), Python 3.13, Node 24.14. uv·cargo·bun이 없어 venv와 npm만 썼다. 전역 설치와 Claude 설정 변경은 하지 않았다.
- 실제로 돌린 버전(계획 때 적은 것과 다른 것): kordoc 4.25.86(계획 4.25.65), python-hwpx 7.3.1(계획 7.0.3), hwp-mcp는 npm 0.3.0이 아닌 GitHub 0.4.0, hwpilot은 npm 패키지가 없어 GitHub 커밋.
- 설치는 `--ignore-scripts`로 했고, 도구마다 설치 스크립트와 네트워크 코드를 먼저 읽었다(각 `report.json`의 `network_findings`). 외부로 문서를 보내는 기능은 호출하지 않았다.
- 입력: `inputs/`(원본의 사본, 원본에는 쓰지 않음). `B_blank.hwp`는 빈 양식이 없어 완성본에서 값 17칸을 비워 만들었다(`harness/make_b_blank.py`).
- 값의 출처: 회사 정보와 실적 수치는 사내 기준 문서와 원본 완성본. 지어낸 값은 없다.
- 도구 실행은 도구마다 별도 에이전트가 맡았고, 한글 판정은 한 곳에서 직렬로 했다. 에이전트의 "성공" 보고는 판정에 쓰지 않았다(hwpilot A는 도구 자체 검사를 통과했지만 한글에서는 손상 파일이었고, hwpx-mcp는 에이전트 보고로 16건 성공이었지만 한글에서는 중첩 표 2개가 사라져 있었다).
- 픽셀 비교: 한글 `CreatePageImage` 110dpi, 채널 차이 24 초과 화소 비율 0.002% 초과를 "바뀐 쪽"으로 봤다. 원본을 두 번 그렸을 때의 차이는 0이다.
- 확대 검사: 채운 칸을 440dpi(비교 렌더의 4배)로 다시 그려 한글 입력본과 나란히 봤다(`renders/_compare/zoom_*.png`, 원본 `renders/_zoom/`). 확대해서 본 범위는 B의 왼쪽 위 칸들, C 91쪽 일반현황 표, D1의 둘째 데이터 행이다. 이 범위에서 글꼴·크기·굵기·정렬은 상위 4개 도구 모두 한글 입력본과 같았고, 다른 점은 rhwp C의 4칸 굵기, kordoc의 전화번호 위치, rhwp·hwp-mcp의 "FAX:" 위치(약 0.5mm 오른쪽)였다. D1의 새 행은 확대 범위 밖이며 110dpi 비교에서 '연 번' 칸 정렬과 그 아래 가로줄 차이가 보였다. 칸별 글자 모양(글꼴·크기·색·음영·굵게·정렬)은 판정 도구가 빈 칸의 값과 자동 대조한다(`verify/*.json`의 `format`).
- 시험하지 않은 것: rhwp 자체 PDF·PNG 렌더, kordoc의 OCR·서식 생성 기능, hwpx-plugins MCP 서버, 문서 `C_alt_rfp.hwpx`, hwpilot.com.
- 한글 자동화의 부작용: 숨긴 한글(`visible=False`)도 뜨는 순간 화면 포커스를 가져간다. 이번 판정에서 약 80번 띄웠고, 사용자가 PC를 쓰는 중에는 방해가 됐다. 사용자가 같은 순간에 한글을 켜면 자기 PID를 가려내지 못해 창 없는 Hwp.exe가 1개 남았다(수동 정리, `hwpsess.py`에 보완 코드 추가, 미검증). 다음에는 사용자가 자리를 비운 시간에 돌리거나 다른 PC에서 돌린다.
