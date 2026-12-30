"""알림이 맞는 때에 한 번만 울리는지 시험한다. 실제 알림은 띄우지 않는다."""

import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path
from unittest.mock import patch

from mcp import Client, StdioServerParameters

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "mcp_client"))
import notify  # noqa: E402


class StageTest(unittest.TestCase):
    def test_stage_by_time(self):
        timed, whole = "2027-01-08 (금) 18:00", "2027-01-08 (금)"
        cases = [
            (timed, "2027-01-04 12:00", None),
            (timed, "2027-01-05 08:59", None),
            (timed, "2027-01-05 09:00", "day3"),
            (timed, "2027-01-06 12:00", "day3"),
            (timed, "2027-01-07 12:00", "day1"),
            (timed, "2027-01-07 22:00", None),
            (timed, "2027-01-08 16:59", "day0"),
            (timed, "2027-01-08 17:00", "hour"),
            (timed, "2027-01-08 18:01", "late"),
            (whole, "2027-01-08 21:59", "day0"),
            (whole, "2027-01-09 03:00", None),
            (whole, "2027-01-09 09:00", "late"),
            ("2027-01-08 (금) 07:30", "2027-01-08 06:40", "hour"),
        ]
        for due, now, expected in cases:
            with self.subTest(due=due, now=now):
                picked = notify.pick_stage(due, datetime.fromisoformat(now))
                self.assertEqual(picked and picked[0], expected)


class CheckTest(unittest.IsolatedAsyncioTestCase):
    async def test_rings_once_and_again_when_changed(self):
        noon = datetime.combine(date.today(), time(12))
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        after = (date.today() + timedelta(days=2)).isoformat()
        rung = []

        def broken(title, text):
            raise subprocess.SubprocessError

        with tempfile.TemporaryDirectory() as folder, patch.object(notify, "SENT", Path(folder) / "sent.db"):
            env = {**os.environ, "SCHEDULE_DB": str(Path(folder) / "test.db")}
            server = StdioServerParameters(
                command=sys.executable, args=[str(ROOT / "mcp_server" / "server.py")], env=env
            )
            async with Client(server) as mcp:

                async def ring(send=lambda *args: rung.append(args)):
                    return await notify.check(mcp, noon, send)

                args = {"kind": "과제", "subject": "빅데이터처리", "title": "보고서", "due": tomorrow}
                await mcp.call_tool("add_schedule", args)
                with self.assertRaises(subprocess.SubprocessError):
                    await ring(broken)
                self.assertEqual(await ring(), 1)  # 실패한 알림은 다시 울린다
                self.assertEqual(await ring(), 0)
                self.assertEqual(rung, [("과제: 보고서", "빅데이터처리, 내일이에요")])
                await mcp.call_tool("update_schedule", {"id": 1, "due": after})
                self.assertEqual(await ring(), 1)
                await mcp.call_tool("update_schedule", {"id": 1, "due": date.today().isoformat()})
                await mcp.call_tool("finish_schedule", {"id": 1})
                self.assertEqual(await ring(), 0)


if __name__ == "__main__":
    unittest.main()
