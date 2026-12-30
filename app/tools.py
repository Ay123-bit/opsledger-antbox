import sqlite3
import time
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from . import db as storage
from .rules import eligibility

class ToolModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

class OrderRecord(ToolModel):
    id: str
    account_id: str
    item: str
    cents: int = Field(ge=0)
    delivered: str
    reason: str
    review: Literal[0, 1]
    customer_notes: str = ""
    tier: Literal["Standard", "Enterprise"]
    region: str
    shipment: str
    refunded_cents: int | None

class OrderInput(ToolModel):
    order_id: str

class EligibilityInput(ToolModel):
    order: OrderRecord

class RefundInput(ToolModel):
    order_id: str
    cents: int
    approval_token: str
    idempotency_key: str

class ToolError(Exception):
    pass

# Hard cap. Lookup never retries past this, including Chaos Mode 503s.
MAX_LOOKUP_ATTEMPTS = 3

def order_lookup(db: sqlite3.Connection, args: OrderInput, chaos: bool, trace: list):
    for attempt in range(1, MAX_LOOKUP_ATTEMPTS + 1):
        started=time.perf_counter()
        if chaos and args.order_id=="1002" and attempt<3:
            time.sleep(0.05*attempt)
            trace.append({"tool":"order_lookup","input":{"order_id":args.order_id},"attempt":attempt,"result":"Temporary 503",
                          "duration_ms":round((time.perf_counter()-started)*1000,2)})
            continue
        order=storage.lookup(db,args.order_id)
        trace.append({"tool":"order_lookup","input":{"order_id":args.order_id},"attempt":attempt,"result":"found" if order else "not found",
                      "duration_ms":round((time.perf_counter()-started)*1000,2)})
        return order
    raise ToolError("Lookup retry limit reached")

def eligibility_engine(args: EligibilityInput, trace: list):
    started=time.perf_counter()
    decision=eligibility(args.order.model_dump())
    trace.append({"tool":"eligibility","input":{"order_id":args.order.id},"result":decision,
                  "duration_ms":round((time.perf_counter()-started)*1000,2)})
    return decision

def refund_executor(db: sqlite3.Connection, args: RefundInput, chaos: bool, trace: list):
    # The caller verifies the pending human approval before invoking this tool.
    if not args.approval_token:
        raise ToolError("Approval required")
    trace.append({"tool":"refund_request","input":{"order_id":args.order_id,"cents":args.cents}})
    existing=db.execute("SELECT refund_id FROM idempotency_keys WHERE key=?",(args.idempotency_key,)).fetchone()
    if existing:
        return dict(db.execute("SELECT * FROM refunds WHERE id=?",(existing[0],)).fetchone())
    order=storage.lookup(db,args.order_id)
    if not order:
        raise ToolError("Order not found")
    previous=order["shipment"]
    started=time.perf_counter()
    with db:
        db.execute("UPDATE shipments SET status='cancelled' WHERE order_id=?",(args.order_id,))
    trace.append({"tool":"shipment_cancel","result":"cancelled",
                  "duration_ms":round((time.perf_counter()-started)*1000,2)})
    try:
        started=time.perf_counter()
        with db:
            cursor=db.execute("INSERT INTO refunds(order_id,cents) VALUES (?,?)",(args.order_id,args.cents))
            rid=cursor.lastrowid
            db.execute("INSERT INTO idempotency_keys VALUES (?,?)",(args.idempotency_key,rid))
        if chaos and args.order_id=="1003":
            trace.append({"tool":"refund_executor","result":"Response timed out after commit",
                          "duration_ms":round((time.perf_counter()-started)*1000,2)})
            raise TimeoutError()
        trace.append({"tool":"refund_executor","result":"committed",
                      "duration_ms":round((time.perf_counter()-started)*1000,2)})
    except (TimeoutError,sqlite3.Error):
        started=time.perf_counter()
        row=db.execute("SELECT * FROM refunds WHERE order_id=?",(args.order_id,)).fetchone()
        trace.append({"tool":"refund_reconcile","result":"committed" if row else "not committed",
                      "duration_ms":round((time.perf_counter()-started)*1000,2)})
        if not row:
            with db:
                db.execute("UPDATE shipments SET status=? WHERE order_id=?",(previous,args.order_id))
                db.execute("INSERT INTO events(order_id,detail) VALUES (?,?)",(args.order_id,"Shipment restored; operations review required"))
            trace.append({"tool":"shipment_restore","result":previous})
            raise ToolError("Shipment restored. Operations review required.")
    return dict(db.execute("SELECT * FROM refunds WHERE order_id=?",(args.order_id,)).fetchone())
