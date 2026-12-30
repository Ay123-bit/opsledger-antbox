from pathlib import Path
from threading import Lock
from uuid import uuid4
from time import perf_counter
import os
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from . import db, agent, policies

app=FastAPI(title="OpsLedger")
sessions={}
lock=Lock()

def metrics(started,trace):
    usage=next((t["usage"] for t in trace if t["tool"]=="intent_classifier"),None)
    tokens=0 if not os.getenv("OPENAI_API_KEY") else None
    cost=0 if not os.getenv("OPENAI_API_KEY") else None
    if usage and usage["input_tokens"] is not None and usage["output_tokens"] is not None:
        tokens=usage["input_tokens"]+usage["output_tokens"]
        cost=usage["cost_usd"]
    return {"duration_ms":round((perf_counter()-started)*1000,2),
            "model_tokens":tokens,"cost_usd":cost}

class ChatRequest(BaseModel):
    message: str = Field(min_length=1,max_length=2000)
    session: str | None = None
    chaos: bool = False

class ApprovalRequest(BaseModel):
    orderId: str = Field(pattern=r"^\d{4}$")
    token: str
    session: str
    chaos: bool = False

def initialize():
    conn=db.connect()
    try:
        db.initialize(conn)
    finally:
        conn.close()

@app.get("/health")
def health():
    return {"status":"ok"}

@app.get("/api/orders")
def orders():
    conn=db.connect()
    try:
        db.initialize(conn)
        return db.ledger(conn)
    finally:
        conn.close()

@app.get("/api/policies")
def documents():
    return [policies.document(k) for k in policies.INDEX]

@app.post("/api/chat")
def chat(req: ChatRequest):
    started=perf_counter()
    with lock:
        sid=req.session if req.session in sessions else str(uuid4())
        state=sessions.setdefault(sid,{})
        conn=db.connect()
        try:
            db.initialize(conn)
            result=agent.chat(conn,state,req.message,req.chaos)
        finally:
            conn.close()
        return {**result,"session":sid,"metrics":metrics(started,result["trace"])}

@app.post("/api/approve")
def approve(req: ApprovalRequest):
    started=perf_counter()
    with lock:
        if req.session not in sessions:
            raise HTTPException(400,"Conversation expired")
        conn=db.connect()
        try:
            db.initialize(conn)
            result=agent.approve(conn,sessions[req.session],req.orderId,req.token,req.chaos)
            return {**result,"session":req.session,"metrics":metrics(started,result["trace"])}
        finally:
            conn.close()

app.mount("/",StaticFiles(directory=Path(__file__).resolve().parent.parent/"static",html=True),name="static")
