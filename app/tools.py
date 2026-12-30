import sqlite3
import time
from typing import Any
from pydantic import BaseModel
from . import db as storage
from .rules import eligibility

class OrderInput(BaseModel):
    order_id: str

class EligibilityInput(BaseModel):
    order: dict[str, Any]

class RefundInput(BaseModel):
    order_id: str
    cents: int
    approval_token: str
    idempotency_key: str

class ToolError(Exception):
    pass

def order_lookup(db: sqlite3.Connection, args: OrderInput, chaos: bool, trace: list):
    for attempt in range(1,4):
        if chaos and args.order_id=="1002" and attempt<3:
            trace.append({"tool":"order_lookup","attempt":attempt,"result":"Temporary 503"})
            time.sleep(0.05*attempt)
            continue
        order=storage.lookup(db,args.order_id)
        trace.append({"tool":"order_lookup","attempt":attempt,"result":"found" if order else "not found"})
        return order
    raise ToolError("Lookup retry limit reached")

def eligibility_engine(args: EligibilityInput, trace: list):
    decision=eligibility(args.order)
    trace.append({"tool":"eligibility","result":decision})
    return decision

def refund_executor(db: sqlite3.Connection, args: RefundInput, chaos: bool, trace: list):
    # The caller verifies the pending human approval before invoking this tool.
    if not args.approval_token:
        raise ToolError("Approval required")
    existing=db.execute("SELECT refund_id FROM idempotency_keys WHERE key=?",(args.idempotency_key,)).fetchone()
    if existing:
        return dict(db.execute("SELECT * FROM refunds WHERE id=?",(existing[0],)).fetchone())
    order=storage.lookup(db,args.order_id)
    if not order:
        raise ToolError("Order not found")
    previous=order["shipment"]
    with db:
        db.execute("UPDATE shipments SET status='cancelled' WHERE order_id=?",(args.order_id,))
    trace.append({"tool":"shipment_cancel","result":"cancelled"})
    try:
        with db:
            cursor=db.execute("INSERT INTO refunds(order_id,cents) VALUES (?,?)",(args.order_id,args.cents))
            rid=cursor.lastrowid
            db.execute("INSERT INTO idempotency_keys VALUES (?,?)",(args.idempotency_key,rid))
        if chaos and args.order_id=="1003":
            trace.append({"tool":"refund_executor","result":"Response timed out after commit"})
            raise TimeoutError()
        trace.append({"tool":"refund_executor","result":"committed"})
    except (TimeoutError,sqlite3.Error):
        row=db.execute("SELECT * FROM refunds WHERE order_id=?",(args.order_id,)).fetchone()
        trace.append({"tool":"refund_reconcile","result":"committed" if row else "not committed"})
        if not row:
            with db:
                db.execute("UPDATE shipments SET status=? WHERE order_id=?",(previous,args.order_id))
                db.execute("INSERT INTO events(order_id,detail) VALUES (?,?)",(args.order_id,"Shipment restored; operations review required"))
            trace.append({"tool":"shipment_restore","result":previous})
            raise ToolError("Shipment restored. Operations review required.")
    return dict(db.execute("SELECT * FROM refunds WHERE order_id=?",(args.order_id,)).fetchone())
