from datetime import date
from .db import TODAY
from .policies import citation

def eligibility(order: dict, today: date = TODAY) -> dict:
    age = (today-date.fromisoformat(order["delivered"])).days
    enterprise = order["tier"] == "Enterprise"
    refs = ["REF-01"] + (["REF-02"] if enterprise else []) + (["REG-01"] if order["region"]=="EU" else [])
    window = 45 if enterprise else 30
    if order["review"]:
        return {"eligible":False,"reason":"Manual review required","refs":["FRA-01"]}
    if not 0 <= age <= window:
        return {"eligible":False,"reason":"Outside return window","refs":refs}
    current = today >= date(2026,1,15)
    refs += ["ADD-01" if current else "FEE-01","FEE-02"]
    rate = (10 if current else 15) if age>14 and not enterprise and order["reason"]!="defective" else 0
    fee = (order["cents"]*rate+50)//100
    return {"eligible":True,"window":window,"rate":rate,"fee":fee,"cents":order["cents"]-fee,"refs":refs}

def describe(d):
    refs = " ".join(citation(r) for r in d["refs"])
    if not d["eligible"]:
        return d["reason"]+". "+refs
    return (f'Eligible within {d["window"]} days. Restocking fee {d["rate"]}% '
            f'(₹{d["fee"]/100:.2f}). Refund ₹{d["cents"]/100:.2f}. '+refs)
