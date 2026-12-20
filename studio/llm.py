"""Single administrator-configured model boundary. No tools or redirects."""
import json
import os
from urllib.parse import urlparse
import httpx
from . import config

def enabled(): return bool(os.getenv("LLM_BASE_URL") and os.getenv("LLM_MODEL"))

def complete_json(messages):
    if not enabled(): raise RuntimeError("Model is not configured")
    base=os.environ["LLM_BASE_URL"].rstrip("/")
    parsed=urlparse(base)
    if parsed.scheme not in {"http","https"} or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise RuntimeError("Invalid model endpoint")
    if config.production() and parsed.scheme!="https":
        raise RuntimeError("Production model endpoint must use HTTPS")
    headers={}
    if os.getenv("LLM_API_KEY"): headers["Authorization"]="Bearer "+os.environ["LLM_API_KEY"]
    with httpx.Client(timeout=30,follow_redirects=False,trust_env=False) as client:
        with client.stream("POST",base+"/chat/completions",headers=headers,json={
            "model":os.environ["LLM_MODEL"],"temperature":0,"response_format":{"type":"json_object"},
            "messages":messages}) as response:
            response.raise_for_status()
            data=bytearray()
            for chunk in response.iter_bytes():
                data.extend(chunk)
                if len(data)>100000: raise ValueError("Model response too large")
    result=json.loads(json.loads(data)["choices"][0]["message"]["content"])
    if not isinstance(result,dict): raise ValueError("Model response must be a JSON object")
    return result
