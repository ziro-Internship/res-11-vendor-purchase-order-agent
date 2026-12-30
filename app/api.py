"""HTTP API and web chat (Day 12). Run: uvicorn app.api:app, then open http://127.0.0.1:8000"""
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictBool, field_validator

from app.graph import build_graph
from app.memory import sqlite_memory
from app.schemas import AgentReply
from app.service import ask, decide

load_dotenv()
app = FastAPI(title="Agent API")
graph = build_graph(checkpointer=sqlite_memory())
WEB_DIR = Path(__file__).resolve().parents[1] / "web"
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


@app.get("/", include_in_schema=False)
def web_chat():
    # Own-origin scripts only, and no framing, so another site cannot trick a user into clicking Approve.
    return FileResponse(WEB_DIR / "index.html", headers={
        "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; base-uri 'none'"})


@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, error: RequestValidationError):
    # Don't echo the input back: it may be huge, private or impossible to encode.
    detail = [{"type": e["type"], "loc": [p for p in e["loc"] if isinstance(p, int) or p.isascii()],
               "msg": e["msg"]} for e in error.errors()]
    return JSONResponse({"detail": detail}, status_code=422)


class TextIn(BaseModel):
    thread_id: str = Field(min_length=1, max_length=100)

    @field_validator("*", mode="before")
    @classmethod
    def valid_text(cls, value):
        if isinstance(value, str) and any("\ud800" <= c <= "\udfff" for c in value):
            raise ValueError("text contains invalid Unicode")
        return value

    @field_validator("thread_id")
    @classmethod
    def not_blank(cls, value):
        if not value.strip():
            raise ValueError("thread_id must not be blank")
        return value


class ChatIn(TextIn):
    message: str = Field(min_length=1, max_length=4000)


class ApproveIn(TextIn):
    approve: StrictBool
    action_id: str | None = Field(default=None, max_length=200)  # pending_action.id


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/chat", response_model=AgentReply)
def chat(body: ChatIn):
    return ask(graph, body.thread_id, body.message)


@app.post("/approve", response_model=AgentReply)
def approve(body: ApproveIn):
    return decide(graph, body.thread_id, body.approve, body.action_id)
