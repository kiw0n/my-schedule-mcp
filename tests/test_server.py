"""MCP로 서버에 연결해 도구를 시험한다. 임시 파일을 써서 내 일정은 건드리지 않는다."""

import json
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from mcp import Client, StdioServerParameters

SERVER = Path(__file__).resolve().parent.parent / "mcp_server" / "server.py"


def day(offset: int) -> str:
    return (date.today() + timedelta(days=offset)).isoformat()


class ServerTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = str(Path(folder.name) / "test.db")

    def client(self) -> Client:
        env = {**os.environ, "SCHEDULE_DB": self.db}
        return Client(StdioServerParameters(command=sys.executable, args=[str(SERVER)], env=env))

    async def call(self, mcp, name, **args) -> dict:
        return json.loads((await mcp.call_tool(name, args)).content[0].text)

    async def add(self, mcp, title="보고서", due=None, **more) -> dict:
        args = {"kind": "과제", "subject": "빅데이터처리", "title": title, "due": due or day(3), **more}
        return await self.call(mcp, "add_schedule", **args)

    async def test_find_order_days_and_late(self):
        async with self.client() as mcp:
            await self.add(mcp, "먼 것", day(20))
            await self.add(mcp, "저녁", day(3), due_time="18:00")
            await self.add(mcp, "아침", day(3), due_time="9:00")
            await self.add(mcp, "지난 것", day(-2))
            found = (await self.call(mcp, "find_schedules", days=7))["schedules"]
            self.assertEqual([one["title"] for one in found], ["지난 것", "아침", "저녁"])
            self.assertEqual([one["d_day"] for one in found], ["D+2", "D-3", "D-3"])
            self.assertEqual([one["late"] for one in found], [True, False, False])

    async def test_bad_input_is_not_saved(self):
        async with self.client() as mcp:
            self.assertIn("error", await self.add(mcp, due="금요일"))
            self.assertIn("error", await self.add(mcp, due_time="25:00"))
            self.assertIn("error", await self.add(mcp, title=" "))
            self.assertEqual((await self.call(mcp, "find_schedules"))["count"], 0)

    async def test_same_schedule_is_saved_once(self):
        async with self.client() as mcp:
            await self.add(mcp)
            self.assertIn("already", await self.add(mcp))
            self.assertEqual((await self.call(mcp, "find_schedules"))["count"], 1)

    async def test_update_changes_only_given_fields(self):
        async with self.client() as mcp:
            await self.add(mcp, memo="PDF 제출", due_time="18:00")
            new = (await self.call(mcp, "update_schedule", id=1, due=day(5), due_time=""))["updated"]
            self.assertEqual((new["d_day"], new["memo"]), ("D-5", "PDF 제출"))
            self.assertNotIn("18:00", new["due"])
            self.assertEqual((await self.call(mcp, "update_schedule", id=1, memo=""))["updated"]["memo"], "")
            for bad in ({}, {"title": ""}, {"due": "내일"}):
                self.assertIn("error", await self.call(mcp, "update_schedule", id=1, **bad))
            self.assertIn("error", await self.call(mcp, "update_schedule", id=99, memo="x"))

    async def test_finish_undo_and_delete(self):
        async with self.client() as mcp:
            await self.add(mcp)
            await self.call(mcp, "finish_schedule", id=1)
            self.assertEqual((await self.call(mcp, "find_schedules"))["count"], 0)
            await self.call(mcp, "update_schedule", id=1, done=False)
            self.assertEqual((await self.call(mcp, "find_schedules"))["count"], 1)
            self.assertIn("deleted", await self.call(mcp, "delete_schedule", id=1))
            self.assertIn("error", await self.call(mcp, "delete_schedule", id=1))

    async def test_old_file_keeps_its_schedules(self):
        conn = sqlite3.connect(self.db)
        conn.execute(
            "CREATE TABLE schedules (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, subject TEXT NOT NULL,"
            " title TEXT NOT NULL, due TEXT NOT NULL, memo TEXT NOT NULL DEFAULT '', done INTEGER NOT NULL DEFAULT 0)"
        )
        conn.execute(
            "INSERT INTO schedules (kind, subject, title, due) VALUES ('시험', '일상속', '기말', ?)", (day(1),)
        )
        conn.commit()
        conn.close()
        async with self.client() as mcp:
            found = (await self.call(mcp, "find_schedules"))["schedules"]
            self.assertEqual([(one["title"], one["d_day"]) for one in found], [("기말", "D-1")])

    async def test_briefing_prompt(self):
        async with self.client() as mcp:
            text = (await mcp.get_prompt("briefing")).messages[0].content.text
            self.assertIn("find_schedules", text)


if __name__ == "__main__":
    unittest.main()
