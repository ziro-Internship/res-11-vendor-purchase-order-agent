"""HTTP API for your agent (Day 12). Run: uvicorn app.api:app --reload"""
from dotenv import load_dotenv
from fastapi import FastAPI
from pydantic import BaseModel, Field, StrictBool

from app.graph import build_graph
from app.memory import sqlite_memory
from app.schemas import AgentReply
from app.service import ask, decide

load_dotenv()
app = FastAPI(title="Agent API")
graph = build_graph(checkpointer=sqlite_memory())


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
