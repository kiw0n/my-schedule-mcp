"""공지 읽기를 시험한다. 학교 서버에 접속하지 않고 지어낸 페이지를 쓴다."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "mcp_server"))
import notices  # noqa: E402
import server  # noqa: E402

ROW = """<tr><td class="num">{num}</td><td class="subject"><a href="/uni/main/page.jsp?cmd=2&amp;parm_bod_uid={id}&amp;"
 title="{title}">{title} &nbsp;</a></td><td class="writer">교무학사팀</td><td class="date">{date}</td></tr>"""
PIN = '<img src="/images/board/ico_notice.gif" alt="공지"/>'
LIST = "<table><tr><th>제목</th></tr>{}</table>".format(
    ROW.format(num=PIN, id=1, title="[휴학] A &amp; B 안내", date="26-12-01")
    + ROW.format(num="9", id=2, title="새 공지", date="26-12-28")
    + ROW.format(num="8", id=1, title="[휴학] A &amp; B 안내", date="26-12-01")
)
VIEW = """<div class="bbs_view"><div class="bbs_info"><dl><dt>제목</dt><dd>휴학 안내</dd></dl></div>
<div class="bbs_con"><div><style>p{}</style><p>신청&nbsp;기간</p><table><tr><td>1차</td><td>1월 8일까지</td></tr></table></div>
<p>끝</p></div><div class="bbs_btn">목록</div></div>"""


class NoticesTest(unittest.TestCase):
    def test_list_is_newest_first_without_repeats(self):
        with patch.object(notices, "fetch", return_value=LIST) as fetch:
            found = server.find_notices("학사", " 휴학 ")["notices"]
        self.assertEqual([(one["id"], one["date"], one["pinned"]) for one in found],
                         [(2, "2026-12-28", False), (1, "2026-12-01", True)])
        self.assertEqual(found[1]["title"], "[휴학] A & B 안내")
        self.assertIn("parm_bod_uid=2", found[0]["url"])
        self.assertEqual(fetch.call_args.kwargs["srchKeyword"], "휴학")

    def test_body_keeps_only_notice_text(self):
        with patch.object(notices, "fetch", return_value=VIEW):
            notice = server.read_notice(1)
        self.assertEqual(notice["body"], "신청 기간\n1차 | 1월 8일까지\n끝")
        self.assertIn("휴학 안내", notice["info"])
        self.assertFalse(notice["cut"])

    def test_missing_page_and_broken_connection_give_reason(self):
        with patch.object(notices, "fetch", return_value="<html></html>"):
            self.assertIn("error", server.read_notice(999))
        with patch.object(notices, "fetch", side_effect=OSError("끊김")):
            self.assertIn("error", server.find_notices())
            self.assertIn("error", server.read_notice(1))


if __name__ == "__main__":
    unittest.main()
