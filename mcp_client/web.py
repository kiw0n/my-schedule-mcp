"""과제·시험 일정 웹사이트. 화면의 버튼과 AI가 같은 MCP 도구를 쓴다. 내 컴퓨터에서만 열린다."""

import asyncio
import contextlib
import json
import os
from pathlib import Path

import uvicorn
from mcp import Client
from openai import AsyncOpenAI, AuthenticationError, OpenAIError
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from chat import BASE_URL, ask, make_rules, server_params, to_openai
from notify import watch

PAGE = Path(__file__).resolve().parent / "index.html"


@contextlib.asynccontextmanager
async def lifespan(app: Starlette):
    """웹사이트가 켜져 있는 동안 MCP 서버 연결을 하나 열어 둔다."""
    async with Client(server_params()) as mcp:
        app.state.mcp = mcp
        app.state.tools = (await mcp.list_tools()).tools
        app.state.messages = []
        app.state.lock = asyncio.Lock()
        reminder = asyncio.create_task(watch(mcp))
        yield
        reminder.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await reminder


async def read_json(request: Request) -> dict | None:
    """다른 사이트가 몰래 보낸 요청을 막으려고 JSON만 받는다."""
    if not request.headers.get("content-type", "").startswith("application/json"):
        return None
    try:
        body = await request.json()
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


def bad(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


async def page(request: Request) -> FileResponse:
    return FileResponse(PAGE, headers={"Cache-Control": "no-cache"})


async def call_tool(request: Request) -> JSONResponse:
    """화면에서 누른 버튼을 MCP 도구 호출로 바꾼다."""
    body = await read_json(request)
    name = request.path_params["name"]
    if body is None or name not in [tool.name for tool in request.app.state.tools]:
        return bad("잘못된 요청입니다.")
    result = await request.app.state.mcp.call_tool(name, body)
    text = "\n".join(part.text for part in result.content if part.type == "text")
    if result.is_error:
        return bad("입력한 내용을 확인해 주세요.")
    answer = json.loads(text)
    return JSONResponse(answer, status_code=400 if "error" in answer else 200)


async def chat(request: Request) -> JSONResponse:
    """AI에게 묻는다. 키는 이번 요청에만 쓰고 저장하지 않는다."""
    body = await read_json(request)
    if body is None:
        return bad("잘못된 요청입니다.")
    state = request.app.state
    question = str(body.get("question", "")).strip()
    key = str(body.get("key", "")).strip() or os.getenv("AI_API_KEY", "")
    if not key:
        return bad("AI 키를 먼저 넣어 주세요.", 401)
    if not question:
        return bad("질문이 비어 있습니다.")
    if question == "/브리핑":
        question = (await state.mcp.get_prompt("briefing")).messages[0].content.text

    async with state.lock:
        before = len(state.messages)
        messages = [{"role": "system", "content": make_rules()}, *state.messages, {"role": "user", "content": question}]
        try:
            async with AsyncOpenAI(base_url=BASE_URL, api_key=key, timeout=60) as ai:
                answer = await ask(ai, state.mcp, to_openai(state.tools), messages)
        except AuthenticationError:
            return bad("AI 키가 틀렸거나 만료됐습니다.", 401)
        except OpenAIError:
            return bad("AI에 연결하지 못했습니다. 잠시 뒤 다시 물어보세요.", 502)
        state.messages = messages[1:]
        used = [call["function"]["name"] for one in state.messages[before:] for call in one.get("tool_calls") or []]
    return JSONResponse({"answer": answer, "tools": used})


async def reset(request: Request) -> JSONResponse:
    if await read_json(request) is None:
        return bad("잘못된 요청입니다.")
    request.app.state.messages = []
    return JSONResponse({"ok": True})


app = Starlette(
    lifespan=lifespan,
    middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])],
    routes=[
        Route("/", page),
        Route("/api/tools/{name}", call_tool, methods=["POST"]),
        Route("/api/chat", chat, methods=["POST"]),
        Route("/api/reset", reset, methods=["POST"]),
    ],
)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(os.getenv("PORT", "8000")), log_level="warning")
