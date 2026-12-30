"""계명대학교 홈페이지의 공개 공지를 읽는다. 로그인이 필요한 곳은 읽지 않는다."""

import re
import ssl
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

import certifi

PAGE = "https://www.kmu.ac.kr/uni/main/page.jsp"
BOARDS = {"학사": 144, "장학": 145, "일반": 143, "모집": 147, "취업": 3445}
MAX_BODY = 8000
KEEP = 600  # 같은 페이지는 10분 동안 다시 받지 않아 학교 서버에 부담을 주지 않는다

_saved: dict[str, tuple[float, str]] = {}


def fetch(**params) -> str:
    """페이지 하나를 받는다. 브라우저인 척하지 않고 프로그램 이름을 밝힌다."""
    url = f"{PAGE}?{urlencode(params)}"
    when, html = _saved.get(url, (0.0, ""))
    if html and time.monotonic() - when < KEEP:
        return html
    # 학교 서버가 중간 인증서를 빼고 보내므로 그것만 더해 준다. 보안 확인은 그대로 한다.
    context = ssl.create_default_context(cafile=certifi.where())
    context.load_verify_locations(Path(__file__).resolve().parent / "kmu_intermediate.pem")
    with urlopen(Request(url, headers={"User-Agent": "my-schedule-mcp/1.0"}), timeout=15, context=context) as response:
        html = response.read().decode("utf-8", errors="replace")
    _saved[url] = (time.monotonic(), html)
    return html


def link(board: str, notice_id: int) -> str:
    return f"{PAGE}?{urlencode({'cmd': 2, 'mnu_uid': BOARDS[board], 'parm_bod_uid': notice_id})}"


class ListParser(HTMLParser):
    """공지 목록의 표에서 번호, 제목, 부서, 날짜를 뽑는다."""

    def __init__(self):
        super().__init__()
        self.rows: list[dict] = []
        self.row: dict | None = None
        self.cell = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "tr":
            self.row = {"id": None, "title": "", "writer": "", "date": "", "pinned": False}
        elif self.row is None:
            return
        elif tag == "td":
            self.cell = attrs.get("class") or ""
        elif tag == "img" and self.cell == "num":
            self.row["pinned"] = True
        elif tag == "a" and self.cell == "subject":
            found = parse_qs(urlsplit(attrs.get("href") or "").query).get("parm_bod_uid", [""])[0]
            if found.isdigit():
                self.row["id"] = int(found)
                self.row["title"] = (attrs.get("title") or "").strip()

    def handle_data(self, data):
        if self.row is not None and self.cell in ("writer", "date"):
            self.row[self.cell] += data.strip()

    def handle_endtag(self, tag):
        if tag == "td":
            self.cell = ""
        elif tag == "tr" and self.row is not None:
            if self.row["id"]:
                if re.fullmatch(r"\d\d-\d\d-\d\d", self.row["date"]):
                    self.row["date"] = "20" + self.row["date"]
                self.rows.append(self.row)
            self.row = None


class ViewParser(HTMLParser):
    """공지 한 개에서 머리글(bbs_info)과 본문(bbs_con)의 글자만 뽑는다."""

    def __init__(self):
        super().__init__()
        self.text = {"bbs_info": "", "bbs_con": ""}
        self.where = None
        self.depth = 0
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        name = dict(attrs).get("class") or ""
        if self.where is None:
            if tag == "div" and name in self.text:
                self.where, self.depth = name, 1
            return
        if tag == "div":
            self.depth += 1
        if tag in ("script", "style"):
            self.skip += 1
        if tag in ("p", "br", "tr", "div", "li", "dl", "h1", "h2", "h3", "h4"):
            self.text[self.where] += "\n"
        elif tag in ("td", "th", "dd"):
            self.text[self.where] += " | "

    def handle_endtag(self, tag):
        if self.where is None:
            return
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        if tag == "div":
            self.depth -= 1
            if self.depth == 0:
                self.where = None

    def handle_data(self, data):
        if self.where and not self.skip:
            self.text[self.where] += data


def tidy(text: str) -> str:
    """빈칸과 빈 줄을 줄여 AI가 읽을 양을 줄인다."""
    lines = (re.sub(r"[\s\u200b]+", " ", line).strip(" |") for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def find(board: str, word: str = "") -> list[dict]:
    params = {"cmd": 1, "mnu_uid": BOARDS[board]}
    if word:
        params |= {"srchEnable": 1, "srchColumn": "bod_title", "srchKeyword": word}
    parser = ListParser()
    parser.feed(fetch(**params))
    unique = {row["id"]: row for row in reversed(parser.rows)}  # 고정 공지는 두 번 나올 수 있다
    rows = sorted(unique.values(), key=lambda row: (row["date"], row["id"]), reverse=True)
    return [{**row, "url": link(board, row["id"])} for row in rows]


def read(board: str, notice_id: int) -> dict | None:
    parser = ViewParser()
    parser.feed(fetch(cmd=2, mnu_uid=BOARDS[board], parm_bod_uid=notice_id))
    body = tidy(parser.text["bbs_con"])
    info = tidy(parser.text["bbs_info"])
    if not info and not body:
        return None
    return {
        "info": info,
        "body": body[:MAX_BODY],
        "cut": len(body) > MAX_BODY,
        "url": link(board, notice_id),
    }
