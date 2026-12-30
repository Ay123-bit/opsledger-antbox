from pathlib import Path
from threading import Lock
from uuid import uuid4
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from . import db, agent, policies

app=FastAPI(title="OpsLedger")
sessions={}
lock=Lock()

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
    with lock:
        sid=req.session if req.session in sessions else str(uuid4())
        state=sessions.setdefault(sid,{})
        conn=db.connect()
        try:
            db.initialize(conn)
            result=agent.chat(conn,state,req.message,req.chaos)
        finally:
            conn.close()
        return {**result,"session":sid}

@app.post("/api/approve")
def approve(req: ApprovalRequest):
    with lock:
        if req.session not in sessions:
            raise HTTPException(400,"Conversation expired")
        conn=db.connect()
        try:
            db.initialize(conn)
            return {**agent.approve(conn,sessions[req.session],req.orderId,req.token,req.chaos),"session":req.session}
        finally:
            conn.close()

app.mount("/",StaticFiles(directory=Path(__file__).resolve().parent.parent/"static",html=True),name="static")
