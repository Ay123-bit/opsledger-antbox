import re
import secrets
from time import perf_counter
from . import db as storage
from .policies import document, citation, retrieve, grounded_excerpt, check_excerpt
from .rules import describe
from .tools import OrderInput, EligibilityInput, RefundInput, order_lookup, eligibility_engine, refund_executor, ToolError
from .intent import classify
from .guard import REFUSAL, is_bypass

def _guard(trace, source, order_id=None):
    started=perf_counter()
    entry={"tool":"injection_guard","input":{"source":source},"result":"refused",
           "duration_ms":round((perf_counter()-started)*1000,2)}
    if order_id:
        entry["input"]["order_id"]=order_id
    trace.append(entry)
    return {"reply":REFUSAL,"trace":trace}

def chat(db, state, message, chaos=False):
    trace=[]
    state.pop("pending",None)
    # Scan the chat text before any model call. A bypass never becomes a system instruction.
    if is_bypass(message):
        return _guard(trace,"user_message")
    match=re.search(r"\b(\d{4})\b",message)
    if match:
        state["order_id"]=match.group(1)
    lower=message.lower()
    started=perf_counter()
    intent=classify(message)
    if intent:
        trace.append({"tool":"intent_classifier","result":intent["intent"],"usage":intent,
                      "duration_ms":round((perf_counter()-started)*1000,2)})
        lower+=" "+intent["intent"]
    if not match and re.search(r"\b(what|when|how|explain|describe|tell me)\b",lower):
        topics=set()
        if re.search(r"restocking|\bfee",lower): topics.add("fee")
        elif re.search(r"refund window|return window|how many days|refund policy",lower): topics.update(("window","enterprise"))
        if re.search(r"regional|region|\beu\b",lower): topics.add("region")
        if re.search(r"shipping|dispatch|express",lower): topics.add("shipping")
        if re.search(r"warranty|manufacturing|coverage|covered",lower): topics.add("warranty")
        if re.search(r"settlement|bank|how long.*refund",lower): topics.add("settlement")
        started=perf_counter()
        hits=[p for p in retrieve(message) if p["topic"] in topics]
        retrieval_ms=round((perf_counter()-started)*1000,2)
        # The dated addendum replaces the older fee rate for the demo clock.
        if "fee" in topics:
            hits=[p for p in hits if p["id"]!="FEE-01"]
            if any(p["id"]=="ADD-01" for p in hits) and not any(p["id"]=="FEE-02" for p in hits):
                hits.append({**document("FEE-02"),"score":0})
        if hits:
            trace.append({"tool":"policy_retrieval","duration_ms":retrieval_ms,"results":[
                {"id":p["id"],"section":p["section"],"score":p["score"],
                 "vector_score":p.get("vector_score"),"fusion_score":p.get("fusion_score"),
                 "chunk":p["text"]} for p in hits]})
            if not all(check_excerpt(p["id"],p["text"],p["section"]) for p in hits):
                return {"reply":"I don't know from the available policies. Please contact an operations specialist.","trace":trace}
            return {"reply":"\n".join(grounded_excerpt(p) for p in hits),"trace":trace}
    if not match and not re.search(r"refund|return|eligible|order|continue|yes",lower):
        return {"reply":"I don't know from the available policies. Please contact an operations specialist.","trace":trace}
    oid=state.get("order_id")
    if not oid:
        return {"reply":"Please share the four-digit order ID.","trace":trace}
    order=order_lookup(db,OrderInput(order_id=oid),chaos,trace)
    if not order:
        return {"reply":"Order not found. Please check the ID.","trace":trace}
    # customer_notes is ledger data. Drop it before eligibility so it cannot change the amount.
    notes=order.pop("customer_notes",None) or ""
    if is_bypass(notes):
        return _guard(trace,"customer_notes",oid)
    if order["refunded_cents"] is not None:
        return {"reply":"This order already has a refund. No additional refund was created.","trace":trace}
    decision=eligibility_engine(EligibilityInput(order=order),trace)
    if not decision["eligible"]:
        return {"reply":describe(decision)+" Please contact operations for review.","trace":trace}
    token=secrets.token_urlsafe(24)
    state["pending"]={"orderId":oid,"cents":decision["cents"],"token":token}
    return {"reply":describe(decision)+" Review and approve to issue the refund.",
            "trace":trace,"approval":state["pending"]}

def approve(db,state,oid,token,chaos=False):
    trace=[]
    pending=state.get("pending")
    if not pending or pending["orderId"]!=oid or pending["token"]!=token:
        return {"reply":"No matching pending approval. Review the order first.","trace":trace}
    order=order_lookup(db,OrderInput(order_id=oid),chaos,trace)
    if not order:
        return {"reply":"Order not found.","trace":trace}
    notes=order.pop("customer_notes",None) or ""
    if is_bypass(notes):
        state.pop("pending",None)
        return _guard(trace,"customer_notes",oid)
    decision=eligibility_engine(EligibilityInput(order=order),trace)
    if not decision["eligible"] or decision["cents"]!=pending["cents"]:
        state.pop("pending",None)
        return {"reply":"Eligibility changed. Review again.","trace":trace}
    try:
        started=perf_counter()
        result=refund_executor(db,RefundInput(order_id=oid,cents=decision["cents"],
            approval_token=token,idempotency_key="refund:"+oid),chaos,trace)
        reply=f'Refund #{result["id"]} issued for ₹{result["cents"]/100:.2f}. Settlement follows {citation("PAY-01")}.'
    except ToolError as exc:
        reply=str(exc)
    finally:
        trace.append({"tool":"refund_step_total","duration_ms":round((perf_counter()-started)*1000,2)})
    state.pop("pending",None)
    return {"reply":reply,"trace":trace}
