"""Request limits, authentication, security headers and low-cardinality telemetry."""
import asyncio
import logging
import os
import time
from uuid import uuid4
import jwt
from prometheus_client import Counter, Histogram
from starlette.responses import JSONResponse
from . import config, security

log=logging.getLogger("studio.http")
requests=Counter("studio_http_requests_total","HTTP requests",["method","status"])
latency=Histogram("studio_http_seconds","HTTP latency",["method"])
MAX_BODY=8*1024*1024
PUBLIC={"/","/api/v1/health","/api/v1/ready","/api/v1/auth/config","/docs","/openapi.json"}

class StudioMiddleware:
    def __init__(self,app):
        self.app=app

    async def __call__(self,scope,receive,send):
        if scope["type"]!="http": return await self.app(scope,receive,send)
        path=scope["path"]; method=scope["method"]
        rid=uuid4().hex; started=time.monotonic(); status=500
        async def traced(message):
            nonlocal status
            if message["type"]=="http.response.start":
                status=message["status"]
                message.setdefault("headers",[]).extend([
                    (b"x-request-id",rid.encode()),(b"x-content-type-options",b"nosniff"),
                    (b"x-frame-options",b"DENY"),(b"referrer-policy",b"no-referrer"),
                    (b"content-security-policy",b"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self' https:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")])
            await send(message)
        async def reject(code,detail):
            await JSONResponse({"detail":detail,"request_id":rid},status_code=code)(scope,receive,traced)
        token=None; actor_token=None
        try:
            if path not in PUBLIC and not path.startswith("/assets/") and path not in {"/docs","/redoc","/openapi.json"}:
                headers=dict(scope["headers"])
                if config.auth_mode()=="dev" and not config.production():
                    principal=security.dev_principal
                else:
                    auth=headers.get(b"authorization",b"").decode("latin1")
                    if not auth.startswith("Bearer "): return await reject(401,"Bearer token required")
                    try:
                        principal=await asyncio.to_thread(security.verify,auth[7:])
                    except (jwt.PyJWTError,KeyError,ValueError):
                        return await reject(401,"Invalid access token")
                if not security.permitted(principal,method,path): return await reject(403,"Insufficient role")
                token=security.tenant_context.set(principal.tenant)
                actor_token=security.actor_context.set(principal.subject)
                scope.setdefault("state",{})["principal"]=principal
            if method in {"POST","PUT","PATCH"}:
                headers=dict(scope["headers"])
                try: length=int(headers.get(b"content-length",b"0"))
                except ValueError: return await reject(400,"Invalid content length")
                if length<0 or length>MAX_BODY: return await reject(413,"Request too large")
                chunks=[]; size=0
                while True:
                    msg=await receive()
                    if msg["type"]=="http.disconnect": return
                    chunk=msg.get("body",b"");size+=len(chunk)
                    if size>MAX_BODY: return await reject(413,"Request too large")
                    chunks.append(chunk)
                    if not msg.get("more_body",False): break
                body=b"".join(chunks); original=receive; delivered=False
                async def replay():
                    nonlocal delivered
                    if not delivered:
                        delivered=True
                        return {"type":"http.request","body":body,"more_body":False}
                    return await original()
                receive=replay
            await self.app(scope,receive,traced)
        finally:
            if actor_token is not None: security.actor_context.reset(actor_token)
            if token is not None: security.tenant_context.reset(token)
            metric_method=method if method in {"GET","POST","PUT","PATCH","DELETE","HEAD","OPTIONS"} else "OTHER"
            requests.labels(metric_method,status).inc()
            latency.labels(metric_method).observe(time.monotonic()-started)
            log.info("http_request",extra={"request_id":rid,"method":metric_method,"status":status,
                                           "duration_ms":round((time.monotonic()-started)*1000,1)})
