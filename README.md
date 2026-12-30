# 과제·시험 일정 MCP

내 과제와 시험 일정을 저장해 두고, 새 대화에서도 "이번 주에 뭐 해야 해?"라고 물어볼 수 있게 하는 MCP입니다.

AI는 내 과제가 무엇이고 마감이 언제인지 혼자서는 모릅니다. 대화를 새로 시작하면 말해 준 것도 잊습니다. 그래서 일정은 서버가 파일에 저장하고, 남은 날짜(D-3)도 서버가 계산합니다.

## 화면

![일정 웹사이트의 PC 화면. 왼쪽에 2주 달력과 마감 순서로 나뉜 일정이 있고, 오른쪽에 AI에게 부탁하는 창이 있다](images/website.png)

<details>
<summary>좁은 화면에서 보기</summary>

<img src="images/mobile.png" width="360" alt="좁은 화면. 달력이 두 줄로 바뀌고 일정이 한 줄로 이어진다">

</details>

화면 속 일정은 지어낸 예시입니다.

## 구조

| 폴더 | 하는 일 |
|---|---|
| `mcp_server/` | **도구를 가진 쪽.** 일정을 저장하고, 찾고, 고치고, 학교 공지를 읽는 도구 일곱 개와 브리핑 프롬프트 |
| `mcp_client/` | **도구를 쓰는 쪽.** 서버에 연결하는 웹사이트(`web.py`), 터미널 챗봇(`chat.py`), 마감 알림(`notify.py`) |

```
나 → 웹사이트 · 터미널 챗봇 · Claude Code ⇄ AI (어떤 도구를 쓸지 고름)
                  ⇅ MCP
         mcp_server/server.py (도구를 실행함) → schedule.db
```

## 도구

| 도구 | 언제 쓰나 | 예 |
|---|---|---|
| `add_schedule` | 과제나 시험이 새로 생겼을 때 | "빅데이터처리 보고서 1월 8일까지야" |
| `find_schedules` | 일정을 물어볼 때 | "이번 주에 급한 거 있어?" |
| `finish_schedule` | 냈거나 끝났을 때 | "보고서 냈어" |
| `update_schedule` | 마감이나 범위가 바뀌었을 때 | "보고서 마감 1월 10일 18시로 미뤄졌어" |
| `delete_schedule` | 잘못 저장했거나 취소됐을 때 | "그 일정 지워 줘" |
| `find_notices` | 학교 공지를 찾을 때 | "휴학 신청 공지 찾아 줘" |
| `read_notice` | 공지 내용을 물어볼 때 | "신청 언제까지야? 일정에 넣어 줘" |

`briefing` 프롬프트는 일주일 할 일을 급한 순서로 정리합니다. 챗봇에서는 `/브리핑`, Claude Code에서는 `/mcp__my-schedule__briefing`이라고 씁니다.

AI가 자주 틀리는 것은 서버가 맡습니다. 남은 날짜와 마감이 지났는지(`late`)를 계산하고, 틀린 날짜는 이유와 함께 돌려보내고, 같은 일정이 두 번 저장되지 않게 막습니다.

### 학교 공지

[계명대학교 홈페이지](https://www.kmu.ac.kr)의 공개 공지(학사, 장학, 일반, 모집, 취업)를 읽습니다. 로그인이 필요한 곳과 첨부파일, 학과 홈페이지는 읽지 않습니다.

- 물어볼 때만 읽고, 같은 페이지는 10분 동안 다시 받지 않습니다.
- 브라우저인 척하지 않고 `my-schedule-mcp`라는 이름을 밝힙니다.
- 학교 서버가 중간 인증서를 빼고 보내서 `kmu_intermediate.pem`(Sectigo의 공개 인증서)을 함께 씁니다. 보안 확인은 끄지 않습니다. 학교가 인증서 발급 기관을 바꾸면 이 파일도 바꿔야 합니다.
- 다른 학교에서 쓰려면 `mcp_server/notices.py`를 그 학교 게시판에 맞게 고칩니다.

AI가 날짜를 잘못 읽을 수 있으니 중요한 마감은 함께 나오는 링크에서 확인하세요.

## 설치

파이썬 3.10 이상이 필요합니다. 이 폴더에서 실행합니다.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## 1. 웹사이트에서 쓰기

```bash
.venv/bin/python mcp_client/web.py
```

브라우저에서 http://127.0.0.1:8000 을 엽니다. 끝낼 때는 터미널에서 Ctrl+C를 누릅니다. 8000번을 다른 프로그램이 쓰면 앞에 `PORT=8010`을 붙입니다.

일정을 보고, 추가하고, 고치는 것은 AI 키 없이 됩니다. 화면의 버튼도 AI와 똑같은 MCP 도구를 부릅니다. AI에게 말로 부탁하려면 화면에 짓다 AI 키를 넣습니다. 키는 저장하지 않으므로 새로고침하면 다시 넣어야 합니다.

내 컴퓨터에서만 열리는 사이트입니다. 로그인이 없으므로 인터넷에 그대로 올리지 마세요.

## 2. 터미널 챗봇에서 쓰기

```bash
.venv/bin/python mcp_client/chat.py
```

짓다 AI 키를 붙여넣고 물어봅니다. 키는 화면에 보이지 않고 파일에도 저장하지 않습니다. 다른 OpenAI 호환 AI를 쓰려면 `AI_BASE_URL`, `AI_MODEL`, `AI_API_KEY` 환경 변수를 설정합니다.

## 3. Claude Code에서 쓰기

이 폴더에서 `claude`를 켜면 `.mcp.json`을 읽습니다. 서버를 쓸지 물으면 허용하고, `/mcp`에서 `my-schedule`을 확인합니다.

어느 폴더에서나 쓰려면 이 폴더에서 한 번 실행하고 Claude Code를 껐다 켭니다.

```bash
claude mcp add --scope user my-schedule -- "$PWD/.venv/bin/python" "$PWD/mcp_server/server.py"
```

연결을 끊으려면 `claude mcp remove --scope user my-schedule`을 실행합니다.

## 4. 마감 알림 받기 (macOS)

마감이 다가오면 소리와 함께 알림이 뜹니다. AI 키는 필요 없습니다.

| 언제 | 조건 |
|---|---|
| 3일 전, 하루 전, 당일 | 오전 9시부터 밤 10시 사이 |
| 한 시간 전 | 시각을 적은 일정만, 밤에도 울림 |
| 마감이 지났을 때 | 끝냄 표시를 안 한 일정만, 오전 9시부터 밤 10시 사이 |

같은 알림은 한 번만 울리고, 마감을 바꾸면 새 날짜에 맞춰 다시 울립니다. 시간은 `notify.py` 위쪽에서 바꿉니다.

웹사이트가 켜져 있으면 저절로 울립니다. 꺼져 있을 때도 받으려면 한 번 예약합니다.

```bash
.venv/bin/python mcp_client/notify.py test       # 알림이 보이는지 확인
.venv/bin/python mcp_client/notify.py install    # 5분마다 자동 확인
.venv/bin/python mcp_client/notify.py uninstall  # 예약 지우기
```

`install`을 처음 실행하면 macOS가 파이썬의 폴더 접근을 허용할지 물을 수 있습니다. 프로젝트가 데스크탑, 문서, 다운로드 폴더에 있으면 **허용**해야 알림이 울립니다. `첫 확인 결과: 알림 0개`처럼 나오면 잘 된 것입니다.

컴퓨터가 꺼져 있거나 잠자는 동안에는 울리지 않고, 켜지면 그때 확인합니다. 프로젝트 폴더를 옮기면 `install`을 다시 실행합니다.

## 확인해 보기

1. "빅데이터처리 3장 보고서 과제가 나왔어. 다음 주 금요일까지야. 내 일정에 저장해 줘"
2. **껐다 켜고 새 대화에서** "내 일정에서 급한 과제 찾아 줘"
3. "그 보고서 냈어"

## 테스트

임시 파일로 시험하므로 내 일정은 바뀌지 않습니다.

```bash
.venv/bin/python -m unittest discover tests
```

일정은 `mcp_server/schedule.db`에만 저장되고, 이 파일은 `.gitignore`에 있어 GitHub에 올라가지 않습니다.

[my-mcp-lab](https://github.com/pekopekopekopayo/my-mcp-lab)을 참고해 만들었습니다.
