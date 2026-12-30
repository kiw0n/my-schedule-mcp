"""과제·시험 일정 챗봇. MCP 서버에 연결해 도구 목록을 받고, AI가 고른 도구를 서버에서 실행한다."""

import asyncio
import getpass
import json
import os
import sys
from datetime import date
from pathlib import Path

from mcp import Client, StdioServerParameters
from openai import AsyncOpenAI, AuthenticationError, OpenAIError

SERVER = Path(__file__).resolve().parent.parent / "mcp_server" / "server.py"
BASE_URL = os.getenv("AI_BASE_URL", "https://hackathon.jitda.io/llm/v1")
MODEL = os.getenv("AI_MODEL", "jitda-chat")
RULES = (
    "너는 대학생의 과제와 시험 일정을 챙기는 비서다. 오늘은 {today} {weekday}요일이다. "
    "일정과 학교 공지에 대한 것은 반드시 도구로 찾아보고, 없으면 없다고 답한다. 한국어로 짧게 답한다."
)


def server_params() -> StdioServerParameters:
    """MCP 서버를 켜는 방법. 일정 파일 위치를 따로 정했으면 서버에도 알려 준다."""
    env = {"SCHEDULE_DB": os.environ["SCHEDULE_DB"]} if os.getenv("SCHEDULE_DB") else None
    return StdioServerParameters(command=sys.executable, args=[str(SERVER)], env=env)


def make_rules() -> str:
    """AI에게 줄 규칙에 오늘 날짜를 넣는다."""
    today = date.today()
    return RULES.format(today=today.isoformat(), weekday="월화수목금토일"[today.weekday()])


def to_openai(tools: list) -> list[dict]:
    """MCP 도구 목록을 AI가 읽는 모양으로 바꾼다."""
    return [
        {
            "type": "function",
            "function": {"name": tool.name, "description": tool.description, "parameters": tool.input_schema},
        }
        for tool in tools
    ]


async def ask(ai: AsyncOpenAI, mcp: Client, tools: list[dict], messages: list[dict]) -> str:
    """AI에게 대화와 도구 목록을 보낸다. AI가 도구를 고르면 MCP 서버에서 실행하고 다시 묻는다."""
    for _ in range(5):
        response = await ai.chat.completions.create(
            model=MODEL, messages=messages, tools=tools, reasoning_effort="none"
        )
        message = response.choices[0].message
        messages.append(message.model_dump(exclude_none=True))
        if not message.tool_calls:
            return message.content or ""
        for call in message.tool_calls:
            print(f"  [도구] {call.function.name} {call.function.arguments}")
            try:
                result = await mcp.call_tool(call.function.name, json.loads(call.function.arguments or "{}"))
                text = "\n".join(part.text for part in result.content if part.type == "text")
            except Exception as error:  # AI가 잘못 불렀으면 이유를 돌려줘서 스스로 고치게 한다
                text = f"도구 오류: {error}"
            messages.append({"role": "tool", "tool_call_id": call.id, "content": text or "결과 없음"})
    return "도구를 다섯 번 넘게 불러서 멈췄습니다."


async def main() -> None:
    key = os.getenv("AI_API_KEY") or getpass.getpass("AI 키 (화면에 안 보임): ").strip()
    if not key:
        sys.exit("AI 키가 비어 있습니다. 다시 실행해서 키를 붙여넣으세요.")
    ai = AsyncOpenAI(base_url=BASE_URL, api_key=key)

    # 1. MCP 서버를 켜고 연결한다
    async with Client(server_params()) as mcp:
        # 2. 서버에 어떤 도구가 있는지 물어보고, AI가 읽는 모양으로 바꾼다
        listed = await mcp.list_tools()
        tools = to_openai(listed.tools)
        print("연결된 도구:", ", ".join(tool.name for tool in listed.tools))
        print("질문을 입력하세요. /브리핑은 이번 주 정리, 그냥 Enter는 끝내기입니다.\n")

        # 3. 질문을 받아 AI에게 묻는다
        messages: list[dict] = [{"role": "system", "content": make_rules()}]
        while question := input("나: ").strip():
            if question == "/브리핑":  # 서버가 준비해 둔 질문(프롬프트)을 받아 온다
                question = (await mcp.get_prompt("briefing")).messages[0].content.text
            before = len(messages)
            messages.append({"role": "user", "content": question})
            try:
                print(f"AI: {await ask(ai, mcp, tools, messages)}\n")
            except AuthenticationError:
                print("AI 키가 틀렸거나 만료됐습니다. 키를 확인하고 다시 실행하세요.")
                return
            except OpenAIError as error:
                del messages[before:]  # 실패한 질문은 빼고 대화를 이어 간다
                print(f"AI 연결 오류: {error}\n잠시 뒤 다시 물어보세요.\n")


if __name__ == "__main__":
    asyncio.run(main())
