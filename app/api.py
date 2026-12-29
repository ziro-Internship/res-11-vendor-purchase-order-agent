"""HTTP API and web chat (Day 12). Run: uvicorn app.api:app, then open http://127.0.0.1:8000"""
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictBool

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


class ChatIn(BaseModel):
    thread_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=4000)


class ApproveIn(BaseModel):
    thread_id: str = Field(min_length=1, max_length=100)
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
