"""Optional model-assisted intent routing. Decisions remain in backend code."""
import json
import os
from urllib.request import Request, urlopen

def classify(message):
    key=os.getenv("OPENAI_API_KEY")
    if not key:
        return None
    payload={
        "model":os.getenv("OPENAI_MODEL","gpt-4o-mini"),
        "messages":[
            {"role":"system","content":"Classify the support request. Return JSON with intent: refund, shipping, warranty, settlement, or other."},
            {"role":"user","content":message}],
        "response_format":{"type":"json_object"},"temperature":0
    }
    request=Request("https://api.openai.com/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type":"application/json","Authorization":"Bearer "+key})
    try:
        with urlopen(request,timeout=5) as response:
            data=json.load(response)
        intent=json.loads(data["choices"][0]["message"]["content"]).get("intent")
        return intent if intent in ("refund","shipping","warranty","settlement","other") else None
    except (OSError,ValueError,KeyError,IndexError):
        return None
