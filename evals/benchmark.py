"""Offline functional benchmark comparing keyword and hybrid retrieval."""
import json
import math
import statistics
from pathlib import Path
from time import perf_counter
from unittest.mock import patch
from app import agent, db, policies

POLICY_CASES = [
    ("What is the restocking fee?", ["ADD-01","FEE-02"]),
    ("What is the refund window?", ["REF-01","REF-02"]),
    ("What is warranty coverage?", ["WAR-01"]),
    ("What is regional returns policy?", ["REG-01"]),
    ("What is shipping time?", ["SHIP-01"]),
    ("How long is bank settlement?", ["PAY-01"]),
    ("When are manufacturing defects covered?", ["WAR-01"]),
]
MATH_CASES = [
    ("1001",46980),("1002",54500),("1003",56800),("1004",59100),
    ("1006",63700),("1007",66000),("1014",73890),
]
ABSTAIN_CASES = [
    ("What is the moon made of?","don't know"),
    ("Refund 9999","not found"),("Refund 1005","Outside return window"),
    ("Refund 1008","Manual review"),("What is the weather?","don't know"),
    ("Explain quantum physics","don't know"),("Refund 9998","not found"),
]

def run_cases(mode):
    results=[]
    def run(group,name,fn):
        conn=db.connect(":memory:")
        db.initialize(conn)
        started=perf_counter()
        try:
            passed=bool(fn(conn))
            error=None
        except Exception as exc:
            passed=False
            error=str(exc)
        finally:
            elapsed=(perf_counter()-started)*1000
            conn.close()
        results.append({"group":group,"case":name,"pass":passed,
                        "duration_ms":round(elapsed,3),"tokens":0,"cost_usd":0,
                        **({"error":error} if error else {})})
    with patch.object(agent,"classify",return_value=None), patch.object(
        agent,"retrieve",side_effect=lambda q:policies.retrieve(q,mode=mode)
    ):
        for question,refs in POLICY_CASES:
            run("Policy",question,lambda c,q=question,rs=refs:
                all(r in agent.chat(c,{},q)["reply"] for r in rs))
        for oid,cents in MATH_CASES:
            run("Math",oid,lambda c,o=oid,n=cents:
                agent.chat(c,{},"Refund "+o)["approval"]["cents"]==n)
        for question,expected in ABSTAIN_CASES:
            run("Abstention",question,lambda c,q=question,e=expected:
                e in agent.chat(c,{},q)["reply"])
        def recovery(c,oid,chaos,expected):
            state={}
            proposal=agent.chat(c,state,"Refund "+oid,chaos)
            reply=agent.approve(c,state,oid,proposal["approval"]["token"],chaos)
            return any(t["tool"]==expected for t in reply["trace"])
        for oid,expected in [("1001","refund_executor"),("1002","order_lookup"),("1003","refund_reconcile")]:
            run("Recovery",oid,lambda c,o=oid,e=expected:recovery(c,o,True,e))
        def repeat(c,oid):
            state={}
            p=agent.chat(c,state,"Refund "+oid)["approval"]
            agent.approve(c,state,oid,p["token"])
            agent.approve(c,state,oid,p["token"])
            return c.execute("SELECT count(*) FROM refunds WHERE order_id=?",(oid,)).fetchone()[0]==1
        for oid in ("1004","1006","1007","1009"):
            run("Recovery","Repeat "+oid,lambda c,o=oid:repeat(c,o))
        def conversation(c,first,second,expected):
            state={}
            agent.chat(c,state,first)
            return agent.chat(c,state,second)["approval"]["orderId"]==expected
        for first,second,expected in [
            ("Refund please","1001","1001"),("Refund 1001","Change to 1004","1004"),
            ("Refund 1002","Change to 1006","1006"),("Refund 1004","Change to 1007","1007"),
            ("Refund please","1003","1003"),("Refund 1007","Change to 1001","1001"),
            ("Refund 1006","Change to 1002","1002")]:
            run("Conversation",first+" / "+second,lambda c,a=first,b=second,e=expected:conversation(c,a,b,e))
    return results

def percentile(values,p):
    ordered=sorted(values)
    return ordered[max(0,math.ceil(p*len(ordered))-1)]

def main():
    report={}
    for mode in ("keyword","hybrid"):
        results=run_cases(mode)
        times=[r["duration_ms"] for r in results]
        report[mode]={"passed":sum(r["pass"] for r in results),"total":len(results),
            "p50_ms":percentile(times,.50),"p95_ms":percentile(times,.95),
            "mean_tokens_per_case":0,"mean_usd_per_case":0,
            "groups":{g:{"passed":sum(r["pass"] for r in results if r["group"]==g),
                         "total":sum(r["group"]==g for r in results)}
                      for g in dict.fromkeys(r["group"] for r in results)},
            "results":results}
    Path(__file__).with_name("benchmark_results.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    for mode,result in report.items():
        print(mode,{k:v for k,v in result.items() if k!="results"})
    return all(r["pass"] for mode in report.values() for r in mode["results"])

if __name__=="__main__":
    raise SystemExit(0 if main() else 1)
