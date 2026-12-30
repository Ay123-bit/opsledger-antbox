from pathlib import Path
import re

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

def retrieve(query):
    words = set(re.findall(r"[a-z]{3,}",query.lower()))
    hits = []
    for key in INDEX:
        doc = document(key)
        score = len(words & set(re.findall(r"[a-z]{3,}",(doc["title"]+" "+doc["text"]).lower())))
        if score:
            hits.append({**doc,"score":score})
    return sorted(hits,key=lambda x:x["score"],reverse=True)
