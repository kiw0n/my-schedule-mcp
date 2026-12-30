"""마감 알림. MCP 서버에서 다가오는 일정을 받아 macOS 알림을 울린다. AI 키는 필요 없다.

python notify.py            지금 한 번 확인한다
python notify.py test       시험 알림을 울린다
python notify.py install    5분마다 자동으로 확인하게 예약한다 (웹사이트를 꺼도 울린다)
python notify.py uninstall  예약을 지운다
"""

import asyncio
import json
import os
import plistlib
import sqlite3
import subprocess
import sys
import time as clock_time
from collections.abc import Callable
from contextlib import closing
from datetime import date, datetime, time, timedelta
from pathlib import Path

from mcp import Client

from chat import server_params

SENT = Path(os.getenv("REMINDER_DB") or Path(__file__).resolve().parent / "reminders.db")
DAYS_BEFORE = (3, 1, 0)  # 마감 며칠 전에 울릴지
HOUR_BEFORE = timedelta(hours=1)  # 시각이 있는 일정은 이만큼 전에 한 번 더 울린다
QUIET_UNTIL, QUIET_FROM = time(9), time(22)  # 밤에는 울리지 않는다 (한 시간 전 알림은 예외)
LABEL = os.getenv("REMINDER_LABEL", "com.my-schedule.notify")
EVERY = 300
WAIT = int(os.getenv("REMINDER_WAIT", "60"))  # install이 첫 확인을 기다리는 시간(초)


def pick_stage(due: str, now: datetime) -> tuple[str, str] | None:
    """지금 울릴 알림 하나를 고른다. due는 서버가 준 "2027-01-08 (금) 18:00" 모양이다."""
    day = date.fromisoformat(due[:10])
    clock = time.fromisoformat(due[-5:]) if due.endswith(tuple("0123456789")) else None
    end = datetime.combine(day, clock or time.max)
    if clock and timedelta(0) <= end - now <= HOUR_BEFORE:
        return "hour", f"{int((end - now).total_seconds() // 60)}분 남았어요"
    if not QUIET_UNTIL <= now.time() < QUIET_FROM:
        return None
    if now > end:
        return "late", "마감이 지났어요. 끝냈다면 끝냄 표시를 해 주세요"
    left = (day - now.date()).days
    for before in sorted(DAYS_BEFORE):
        if left <= before:
            return f"day{before}", {0: "오늘이에요", 1: "내일이에요"}.get(left, f"{left}일 남았어요")
    return None


def show(title: str, text: str) -> None:
    """macOS 알림을 소리와 함께 띄운다. 일정 속 글이 명령으로 실행되지 않게 인자로만 넘긴다."""
    if sys.platform != "darwin":
        print(f"[알림] {title}: {text}", file=sys.stderr)
        return
    script = 'on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv) sound name "Glass"\nend run'
    subprocess.run(["osascript", "-e", script, title, text], check=True, capture_output=True, timeout=20)


async def check(mcp: Client, now: datetime | None = None, send: Callable[[str, str], None] = show) -> int:
    """울릴 때가 된 일정을 찾아 알린다. 같은 알림은 한 번만 울리고, 마감이 바뀌면 다시 울린다."""
    now = now or datetime.now()
    result = await mcp.call_tool("find_schedules", {"days": max(DAYS_BEFORE)})
    count = 0
    with closing(sqlite3.connect(SENT, timeout=30)) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS sent (id INTEGER, due TEXT, stage TEXT, PRIMARY KEY (id, due, stage))")
        for one in json.loads(result.content[0].text)["schedules"]:
            picked = pick_stage(one["due"], now)
            if picked is None:
                continue
            # 먼저 적어 두어서 웹사이트와 예약이 동시에 확인해도 한 번만 울린다
            key = (one["id"], one["due"], picked[0])
            with conn:
                if not conn.execute("INSERT OR IGNORE INTO sent VALUES (?, ?, ?)", key).rowcount:
                    continue
            try:
                await asyncio.to_thread(send, f"{one['kind']}: {one['title']}", f"{one['subject']}, {picked[1]}")
                count += 1
            except (OSError, subprocess.SubprocessError):
                with conn:  # 못 울렸으면 다음에 다시 울린다
                    conn.execute("DELETE FROM sent WHERE id = ? AND due = ? AND stage = ?", key)
                raise
    return count


async def watch(mcp: Client) -> None:
    """웹사이트가 켜져 있는 동안 1분마다 확인한다."""
    while True:
        try:
            await check(mcp)
        except Exception as error:  # 알림이 실패해도 웹사이트는 계속 돌아가야 한다
            print(f"알림 오류: {error}", file=sys.stderr)
        await asyncio.sleep(60)


async def check_once() -> None:
    async with Client(server_params()) as mcp:
        print(f"{datetime.now():%m-%d %H:%M} 알림 {await check(mcp)}개", flush=True)


def install() -> None:
    """launchd에 5분마다 확인하도록 등록한다. 로그인하면 자동으로 켜진다."""
    if sys.platform != "darwin":
        sys.exit("자동 예약은 macOS에서만 됩니다.")
    log = Path.home() / "Library/Logs" / f"{LABEL}.log"
    before = log.stat().st_size if log.exists() else 0
    env = {name: os.environ[name] for name in ("SCHEDULE_DB", "REMINDER_DB") if os.getenv(name)}
    plist().parent.mkdir(parents=True, exist_ok=True)
    plist().write_bytes(
        plistlib.dumps(
            {
                "Label": LABEL,
                "ProgramArguments": [sys.executable, str(Path(__file__).resolve())],
                "StartInterval": EVERY,
                "RunAtLoad": True,
                "EnvironmentVariables": {"PYTHONUTF8": "1", **env},
                "StandardOutPath": str(log),
                "StandardErrorPath": str(log),
            }
        )
    )
    launchctl("bootout", f"gui/{os.getuid()}/{LABEL}", check=False)
    launchctl("bootstrap", f"gui/{os.getuid()}", str(plist()))
    print("예약했습니다. 첫 확인을 기다립니다.")
    print("파이썬이 폴더에 접근하려 한다는 창이 뜨면 '허용'을 누르세요.", flush=True)
    for _ in range(WAIT):
        clock_time.sleep(1)
        if log.exists() and log.stat().st_size > before:
            print(f"첫 확인 결과: {log.read_text(encoding='utf-8')[-300:].strip().splitlines()[-1]}\n기록: {log}")
            return
    print("아직 첫 확인이 끝나지 않았습니다. 시스템 설정 > 개인정보 보호 및 보안 > 파일 및 폴더에서")
    print("python의 데스크탑 폴더를 허용한 뒤 install을 다시 실행하세요.")


def uninstall() -> None:
    launchctl("bootout", f"gui/{os.getuid()}/{LABEL}", check=False)
    plist().unlink(missing_ok=True)
    print("예약을 지웠습니다.")


def plist() -> Path:
    return Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"


def launchctl(*args: str, check: bool = True) -> None:
    subprocess.run(["launchctl", *args], check=check, capture_output=True)


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "check"
    if command == "check":
        asyncio.run(check_once())
    elif command == "test":
        show("과제: 시험 알림", "이 알림이 보이면 잘 되는 거예요")
        print("시험 알림을 보냈습니다. 안 보이면 시스템 설정의 알림에서 '스크립트 편집기'를 허용하세요.")
    elif command == "install":
        install()
    elif command == "uninstall":
        uninstall()
    else:
        sys.exit(__doc__)
