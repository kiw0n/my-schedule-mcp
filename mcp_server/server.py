"""과제·시험 일정 MCP 서버. 내 일정을 저장하고, 새 대화에서도 남은 날짜와 함께 찾아 준다."""

import os
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import Literal

from mcp.server.mcpserver import MCPServer

DB = Path(os.getenv("SCHEDULE_DB") or Path(__file__).resolve().parent / "schedule.db")
WEEKDAYS = "월화수목금토일"

server = MCPServer("my-schedule")


def connect() -> sqlite3.Connection:
    """일정 파일을 연다. 없으면 새로 만든다."""
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE IF NOT EXISTS schedules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL,
            subject TEXT NOT NULL,
            title TEXT NOT NULL,
            due TEXT NOT NULL,
            memo TEXT NOT NULL DEFAULT '',
            done INTEGER NOT NULL DEFAULT 0
        )"""
    )
    return conn


def d_day(due: date) -> str:
    """오늘부터 며칠 남았는지 D-3, D-Day, D+2 모양으로 만든다."""
    left = (due - date.today()).days
    if left == 0:
        return "D-Day"
    return f"D-{left}" if left > 0 else f"D+{-left}"


def to_dict(row: sqlite3.Row) -> dict:
    """저장된 한 줄을 AI가 읽기 쉬운 모양으로 바꾼다. 날짜 계산은 AI 대신 여기서 한다."""
    due = date.fromisoformat(row["due"])
    return {
        "id": row["id"],
        "kind": row["kind"],
        "subject": row["subject"],
        "title": row["title"],
        "due": f"{row['due']} ({WEEKDAYS[due.weekday()]})",
        "d_day": d_day(due),
        "memo": row["memo"],
        "done": bool(row["done"]),
    }


@server.tool()
def add_schedule(kind: Literal["과제", "시험"], subject: str, title: str, due: str, memo: str = "") -> dict:
    """내 과제나 시험 일정을 새로 저장한다. 사용자가 과제가 나왔다거나 시험이 잡혔다고 말하면 쓴다.

    subject는 과목 이름, title은 할 일이나 시험 이름이다. 예: "빅데이터처리", "3장 실습 보고서"
    due는 마감일이나 시험일이고 반드시 YYYY-MM-DD로 쓴다. "다음 주 금요일"은 오늘 날짜로 계산해 바꾼다.
    memo에는 시험 범위, 제출 방법, 시각처럼 더 말한 것을 적는다.
    과목이나 날짜를 모르면 지어내지 말고 사용자에게 먼저 물어본다.
    """
    if not subject.strip() or not title.strip():
        return {"error": "과목과 제목이 비어 있음. 사용자에게 물어볼 것."}
    try:
        day = date.fromisoformat(due.strip()).isoformat()
    except ValueError:
        return {"error": f"날짜 '{due}'를 읽을 수 없음. YYYY-MM-DD로 다시 부를 것."}

    with closing(connect()) as conn, conn:
        cursor = conn.execute(
            "INSERT INTO schedules (kind, subject, title, due, memo) VALUES (?, ?, ?, ?, ?)",
            (kind, subject.strip(), title.strip(), day, memo.strip()),
        )
        row = conn.execute("SELECT * FROM schedules WHERE id = ?", (cursor.lastrowid,)).fetchone()
        return {"saved": to_dict(row)}


@server.tool()
def find_schedules(words: list[str] | None = None, days: int | None = None, include_done: bool = False) -> dict:
    """내 과제·시험 일정을 마감이 빠른 순서로 찾는다.

    "이번 주에 뭐 해야 해?", "시험 언제야?", "급한 과제 있어?" 같은 질문을 받으면 답하기 전에 먼저 쓴다.
    words에는 과목이나 제목의 낱말을 넣는다. 하나라도 들어 있으면 찾는다. 예: ["빅데이터", "빅데"]
    전체 일정을 볼 때는 words를 비운다. "과제"나 "시험"을 넣으면 그 종류만 찾는다.
    days는 오늘부터 며칠 안의 일정만 볼 때 쓴다. 예: 일주일이면 7. 마감이 지났는데 안 끝낸 것도 함께 나온다.
    끝낸 일정까지 보려면 include_done을 true로 한다.
    남은 날짜는 직접 계산하지 말고 결과의 d_day를 그대로 말한다. D+2는 이틀 지났다는 뜻이다.
    결과가 비어 있으면 저장된 일정이 없다고 답하고 지어내지 않는다.
    """
    with closing(connect()) as conn:
        rows = conn.execute("SELECT * FROM schedules ORDER BY due, id").fetchall()

    words = [word.strip().lower() for word in words or [] if word.strip()]
    found = []
    for row in rows:
        text = f"{row['kind']} {row['subject']} {row['title']} {row['memo']}".lower()
        if row["done"] and not include_done:
            continue
        if words and not any(word in text for word in words):
            continue
        if days is not None and (date.fromisoformat(row["due"]) - date.today()).days > days:
            continue
        found.append(to_dict(row))
    return {"today": date.today().isoformat(), "count": len(found), "schedules": found[:30]}


@server.tool()
def finish_schedule(id: int) -> dict:
    """과제를 냈거나 시험이 끝났을 때 그 일정을 끝낸 것으로 표시한다. 기록은 지우지 않는다.

    id는 짐작하지 말고 find_schedules로 먼저 찾는다. 맞는 일정이 여러 개면 어느 것인지 사용자에게 물어본다.
    """
    with closing(connect()) as conn, conn:
        conn.execute("UPDATE schedules SET done = 1 WHERE id = ?", (id,))
        row = conn.execute("SELECT * FROM schedules WHERE id = ?", (id,)).fetchone()
    if row is None:
        return {"error": f"{id}번 일정이 없음. find_schedules로 다시 찾을 것."}
    return {"finished": to_dict(row)}


if __name__ == "__main__":
    server.run()
