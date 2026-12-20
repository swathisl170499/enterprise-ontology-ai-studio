"""Verified JWT identity and application authorization."""
import os
import re
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
import jwt
from . import config

tenant_context = ContextVar("tenant",default=None)
actor_context = ContextVar("actor",default="system")

@dataclass(frozen=True)
class Principal:
    subject: str
    tenant: str
    roles: frozenset[str]

def tenant():
    value = tenant_context.get()
    if value: return value
    if config.auth_mode()=="dev" and not config.production(): return "demo"
    raise RuntimeError("Tenant context is required")

@lru_cache(maxsize=4)
def jwks_client(url):
    return jwt.PyJWKClient(url,cache_keys=False,lifespan=300,timeout=5)

def verify(token):
    key = jwks_client(os.environ["OIDC_JWKS_URL"]).get_signing_key_from_jwt(token).key
    claims = jwt.decode(token,key,algorithms=["RS256"],audience=os.environ["OIDC_AUDIENCE"],
                        issuer=os.environ["OIDC_ISSUER"],options={"require":["exp","iat","iss","aud","sub"]},
                        leeway=15)
    tid = claims.get(os.getenv("OIDC_TENANT_CLAIM","tenant_id"))
    roles = claims.get(os.getenv("OIDC_ROLES_CLAIM","roles"),[])
    if not isinstance(tid,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}",tid):
        raise jwt.InvalidTokenError("Invalid tenant")
    if not isinstance(roles,list) or any(not isinstance(r,str) for r in roles):
        raise jwt.InvalidTokenError("Invalid roles")
    return Principal(claims["sub"],tid,frozenset(roles) & {"viewer","editor","reviewer","admin"})

def permitted(principal,method,path):
    if "admin" in principal.roles: return True
    if path.endswith("/workspace/bootstrap"): return False
    if path=="/metrics" or path.endswith("/audit"): return False
    if method in {"GET","HEAD"} or path.endswith(("/scenario-suggestions","/knowledge/search","/knowledge/answer")):
        return bool(principal.roles & {"viewer","editor","reviewer"})
    if "/reviews/" in path: return "reviewer" in principal.roles
    return "editor" in principal.roles

dev_principal = Principal("local-developer","demo",frozenset({"admin"}))
