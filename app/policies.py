from pathlib import Path
import re
from collections import Counter
from math import log, sqrt

DOCS = Path(__file__).resolve().parent.parent / "data" / "docs"
INDEX = {
    "REF-01":("1.1","window"), "REF-02":("2.1","enterprise"),
    "FEE-01":("3.1","fee"), "FEE-02":("3.2","fee"),
    "ADD-01":("1","fee"), "REG-01":("4.1","region"),
    "SHIP-01":("5.1","shipping"), "WAR-01":("6.1","warranty"),
    "FRA-01":("7.1","review"), "PAY-01":("8.1","settlement")
}
def document(doc_id):
    section,topic = INDEX[doc_id]
    parts = (DOCS / (doc_id+".md")).read_text(encoding="utf-8").strip().split("\n\n")
    return {"id":doc_id,"section":section,"topic":topic,"title":parts[0].lstrip("# "),"text":parts[-1]}

def citation(doc_id):
    return "["+doc_id+" §"+INDEX[doc_id][0]+"]"

def terms(text):
    return re.findall(r"[a-z]{3,}",text.lower())

def cosine(a,b):
    denominator=sqrt(sum(v*v for v in a.values())*sum(v*v for v in b.values()))
    return sum(v*b.get(k,0) for k,v in a.items())/denominator if denominator else 0

def retrieve(query, mode="hybrid"):
    words = set(re.findall(r"[a-z]{3,}",query.lower()))
    aliases = {
        "restocking":"fee", "fees":"fee", "coverage":"warranty",
        "manufacturing":"warranty", "regional":"region", "returns":"return",
        "covered":"warranty", "express":"shipping", "bank":"settlement"
    }
    words |= {aliases[w] for w in list(words) if w in aliases}
    stop = {"what","when","does","the","and","for","are","how","can","with","policy","from","about","does","qualify","for"}
    words -= stop
    docs=[document(key) for key in INDEX]
    hits = []
    for doc in docs:
        indexed = set(re.findall(r"[a-z]{3,}",(doc["title"]+" "+doc["text"]+" "+doc["topic"]).lower()))
        score = len(words & indexed)
        if score:
            hits.append({**doc,"score":score})
    keyword=sorted(hits,key=lambda x:(-x["score"],x["id"]))
    if mode=="keyword" or not keyword:
        return keyword
    if mode!="hybrid":
        raise ValueError("Unknown retrieval mode")
    counts=[Counter(terms(d["title"]+" "+d["text"]+" "+d["topic"])) for d in docs]
    frequency=Counter(w for count in counts for w in count)
    idf={w:log((len(docs)+1)/(n+1))+1 for w,n in frequency.items()}
    def vector(count):
        return {w:(1+log(n))*idf[w] for w,n in count.items() if w in idf}
    q=vector(Counter(words))
    similarities={d["id"]:cosine(q,vector(c)) for d,c in zip(docs,counts)}
    vector_order=sorted((p for p in keyword if similarities[p["id"]]>0),
                        key=lambda p:(-similarities[p["id"]],p["id"]))
    # Reciprocal rank fusion combines lexical overlap and sparse TF-IDF cosine.
    fused={p["id"]:0.0 for p in keyword}
    for ranking in (keyword,vector_order):
        for rank,p in enumerate(ranking,1):
            fused[p["id"]]+=1/(60+rank)
    return sorted(({**p,"vector_score":round(similarities[p["id"]],5),
                     "fusion_score":round(fused[p["id"]],6)} for p in keyword),
                  key=lambda p:(-p["fusion_score"],p["id"]))

def grounded_excerpt(doc):
    """Return the exact indexed section text with its citation."""
    return document(doc["id"])["text"]+" "+citation(doc["id"])

def check_excerpt(doc_id, claim, section):
    """Exact-source validation for extractive policy answers."""
    doc=document(doc_id)
    return section==doc["section"] and claim==doc["text"]
