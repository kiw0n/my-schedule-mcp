# 과제·시험 일정 MCP

내 과제와 시험 일정을 저장해 두고, 새 대화에서도 "이번 주에 뭐 해야 해?"라고 물어볼 수 있게 하는 MCP입니다.

AI는 내 과제가 무엇이고 마감이 언제인지 혼자서는 모릅니다. 대화를 새로 시작하면 말해 준 것도 잊습니다. 그래서 일정은 서버가 파일에 저장하고, 남은 날짜(D-3)도 서버가 계산합니다.

| 폴더 | 하는 일 |
|---|---|
| `mcp_server/` | **도구를 가진 쪽.** 일정을 저장하고 찾고 끝냄 표시를 하는 도구 세 개 |
| `mcp_client/` | **도구를 쓰는 쪽.** 서버에 연결해서 AI가 도구를 쓰게 하는 챗봇 |

```
나 → mcp_client/chat.py 또는 Claude Code ⇄ AI (어떤 도구를 쓸지 고름)
                  ⇅ MCP
         mcp_server/server.py (도구를 실행함) → schedule.db
```

## 도구

| 도구 | 언제 쓰나 | 예 |
|---|---|---|
| `add_schedule` | 과제나 시험이 새로 생겼을 때 | "빅데이터처리 보고서 1월 8일까지야" |
| `find_schedules` | 일정을 물어볼 때 | "이번 주에 급한 거 있어?" |
| `finish_schedule` | 냈거나 끝났을 때 | "보고서 냈어" |

## 설치

파이썬 3.10 이상이 필요합니다. 이 폴더에서 실행합니다.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## 1. 내 챗봇에서 쓰기

```bash
.venv/bin/python mcp_client/chat.py
```

짓다 AI 키를 붙여넣고 물어봅니다. 키는 화면에 보이지 않고 파일에도 저장하지 않습니다. 다른 OpenAI 호환 AI를 쓰려면 `AI_BASE_URL`, `AI_MODEL`, `AI_API_KEY` 환경 변수를 설정합니다.

## 2. Claude Code에서 쓰기

이 폴더에서 `claude`를 켜면 `.mcp.json`을 읽습니다. 서버를 쓸지 물으면 허용하고, `/mcp`에서 `my-schedule`을 확인합니다.

어느 폴더에서나 쓰려면 이 폴더에서 한 번 실행하고 Claude Code를 껐다 켭니다.

```bash
claude mcp add --scope user my-schedule -- "$PWD/.venv/bin/python" "$PWD/mcp_server/server.py"
```

연결을 끊으려면 `claude mcp remove --scope user my-schedule`을 실행합니다.

## 확인해 보기

1. "빅데이터처리 3장 보고서 과제가 나왔어. 다음 주 금요일까지야. 내 일정에 저장해 줘"
2. **껐다 켜고 새 대화에서** "내 일정에서 급한 과제 찾아 줘"
3. "그 보고서 냈어"

일정은 `mcp_server/schedule.db`에만 저장되고, 이 파일은 `.gitignore`에 있어 GitHub에 올라가지 않습니다.

[my-mcp-lab](https://github.com/pekopekopekopayo/my-mcp-lab)을 참고해 만들었습니다.
