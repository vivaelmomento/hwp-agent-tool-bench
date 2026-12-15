# 도구 실행 규칙 (모든 도구 공통)

작업 폴더: 저장소 루트 (아래 경로는 모두 이 폴더 기준)

## 할 일
`tasks/tasks.json`의 문서 A, B, C, D1, D2, E 과제를 **맡은 도구 하나만으로** 수행한다.

- 입력: 각 과제의 `input` (`inputs/` 아래. 읽기만 하고 고치지 않는다. 필요하면 `tools/<도구>/work/`로 복사해서 쓴다)
- 출력: `outputs/<도구>/<output>` (과제의 `output` 이름 그대로. 형식이 바뀌면 확장자만 바꾸고 보고서에 적는다)
- 칸 주소: `table`은 문서 최상위 표의 순번(0부터, 문서 순서), `nested`는 그 표의 어느 칸 안 몇 번째 표인지, `row`/`col`은 병합을 편 논리 격자 좌표다. `inputs/dump/<입력 이름>.tables.json`이 같은 좌표로 뽑은 덤프다. 도구의 주소 체계가 다르면 `label`(사람 말 설명)로 칸을 찾는다.
- 연산:
  - `set_cell`: 그 칸의 내용을 `value`로 만든다. `\n`은 문단 나눔이다.
  - `replace_in_cell`: 그 칸 안의 `find`를 `replace`로 바꾼다. 칸의 나머지 글자는 그대로 둔다. 같은 문구가 문서 다른 곳에 있어도 그 칸만 바꾼다.
  - `replace_all`: 문서 전체에서 바꾼다. `expect_count`와 실제 바뀐 수를 비교해 적는다.
  - `insert_row`, `insert_image`, `read_all_text`: 과제 설명대로.
- 원래 칸의 글꼴·크기·정렬·음영은 건드리지 않는 것이 목표다. 도구가 서식을 바꿔 버리면 그대로 두고 보고서에 적는다(다른 방법으로 덮지 않는다).

## 지켜야 할 것
1. **한 도구만 쓴다.** 그 도구의 CLI·MCP·공개 API로 못 하는 연산은 실패로 적고 넘어간다. 다른 도구, 직접 XML·바이너리 수정, 정규식 치환으로 대신해서 성공처럼 만들지 않는다. 연산 일부만 된 출력도 저장한다.
2. **한글(Hwp.exe)과 pyhwpx를 실행하지 않는다.** 한글에서 열리는지, 쪽수와 렌더가 같은지는 리드가 따로 검증한다. 자기 점검은 그 도구의 읽기 명령으로만 한다.
3. **설치는 `tools/<도구>/` 안에서만** 한다. `npm install --ignore-scripts`(로컬 node_modules), `npx`(캐시 사용은 허용), `python -m venv tools/<도구>/.venv` + 그 venv의 pip. 이 PC에는 uv·cargo·bun이 없다. 전역 설치(`npm -g`, `pip install --user`, winget, cargo, rustup), `claude plugin install`, `claude mcp add`, `~/.claude` 수정은 하지 않는다. bun이 꼭 필요하면 공식 릴리스 zip을 `tools/<도구>/bin/`에 풀어 그 경로로만 실행한다. 소스 빌드에 Rust 등 새 도구 모음이 필요하면 "설치 불가"로 적는다.
4. **설치 전에 살핀다.** package.json의 install/postinstall 스크립트, 그리고 코드의 네트워크 호출(fetch, http, https, axios, 텔레메트리, 업데이트 확인)을 grep으로 훑고 결과를 보고서 `network_findings`에 적는다. 문서 내용을 외부 서버로 보내는 기능은 호출하지 않는다. 의심스러운 것(자격증명 읽기, 홈 폴더 훑기, 난독화)이 보이면 실행을 멈추고 그대로 보고한다.
5. **MCP 서버**는 Claude 설정에 붙이지 않는다. `npx @modelcontextprotocol/inspector --cli ...`나 stdio JSON-RPC를 직접 보내는 스크립트로 호출한다.
6. 원본 문서가 있는 드라이브에는 접근하지 않는다. 필요한 파일은 `inputs/`에 다 있다. `.env`나 자격증명 파일을 읽지 않는다. 도구 실행에 토큰·키 환경 변수를 넘기지 않는다.
7. 문서 B에는 비공개 대상 고객 상호가 들어 있다. 보고서·메모·최종 메시지에 그 상호를 적지 않는다("비공개 고객사"로 쓴다).
8. 같은 실패가 3번 되풀이되면 실패로 적고 다음으로 넘어간다. 전체 40분 안쪽을 목표로 한다.

## 남길 것
- `tools/<도구>/scripts/`: 실제로 돌린 스크립트
- `outputs/<도구>/report.json`:

```json
{
  "tool": "이름", "version": "실제로 돌린 버전(커밋 해시 포함)", "interface": "cli | mcp | library",
  "install": {"how": "명령", "seconds": 0, "problems": "없으면 빈 문자열"},
  "network_findings": "설치 스크립트·네트워크 호출 점검 결과",
  "docs": {
    "A": {"status": "done | partial | failed | unsupported", "output": "outputs/<도구>/A.hwp",
          "seconds": 0, "ops_total": 6, "ops_done": 6,
          "ops_failed": [{"op": "어느 연산", "why": "에러 메시지나 이유"}],
          "notes": "서식 변화, 주소 지정 방식, 특이점"}
  },
  "ergonomics": "에이전트가 쓰기 편한 정도: 칸 참조 방식, 출력 형식, 에러 메시지 품질",
  "repro": ["실패·성공을 재현하는 명령 몇 줄"]
}
```

`seconds`는 도구 명령이 실제로 돈 시간이다(조사·시행착오 시간 제외). `status`는 스스로 본 결과일 뿐이고 최종 판정은 리드 검증에서 난다.
- 마지막 메시지: 300단어 이내 요약(문서별 상태, 못 한 연산과 이유, 쓰기 편한 정도, 주의할 점).
