"""Runtime configuration. Production refuses unsafe defaults."""
import os
from urllib.parse import urlparse

def production():
    return os.getenv("STUDIO_ENV","development") == "production"

def database_url():
    return os.getenv("DATABASE_URL", "sqlite:///" + os.getenv("STUDIO_DB","studio-v2.sqlite"))

def auth_mode():
    return os.getenv("STUDIO_AUTH_MODE", "oidc" if production() else "dev")

def validate():
    if os.getenv("STUDIO_ENV","development") not in {"development","test","production"}:
        raise RuntimeError("Invalid STUDIO_ENV")
    if auth_mode() not in {"dev","oidc"}: raise RuntimeError("Invalid authentication mode")
    if auth_mode() == "oidc":
        for key in ("OIDC_ISSUER","OIDC_AUDIENCE","OIDC_JWKS_URL"):
            if not os.getenv(key): raise RuntimeError(f"{key} is required")
        if production():
            for key in ("OIDC_ISSUER","OIDC_JWKS_URL","OIDC_AUTHORIZATION_URL","OIDC_TOKEN_URL","OIDC_CLIENT_ID","OIDC_REDIRECT_URI"):
                if urlparse(os.getenv(key,"")).scheme != "https" and key != "OIDC_CLIENT_ID":
                    raise RuntimeError(f"{key} must be HTTPS")
                if not os.getenv(key): raise RuntimeError(f"{key} is required")
                if key != "OIDC_CLIENT_ID":
                    parsed=urlparse(os.environ[key])
                    if not parsed.hostname or parsed.username or parsed.password:
                        raise RuntimeError(f"Invalid URL for {key}")
    if production():
        if auth_mode() != "oidc": raise RuntimeError("Production requires OIDC")
        if not database_url().startswith("postgresql+psycopg://"):
            raise RuntimeError("Production requires PostgreSQL via psycopg")
        if os.getenv("STUDIO_EMBEDDED_WORKER","false").lower() == "true":
            raise RuntimeError("Run a separate worker in production")

def embedded_worker():
    return os.getenv("STUDIO_EMBEDDED_WORKER","false" if production() else "true").lower()=="true"

def public_auth():
    return {"mode":auth_mode(), "authorization_url":os.getenv("OIDC_AUTHORIZATION_URL"),
            "token_url":os.getenv("OIDC_TOKEN_URL"),"client_id":os.getenv("OIDC_CLIENT_ID"),
            "redirect_uri":os.getenv("OIDC_REDIRECT_URI"),"scope":os.getenv("OIDC_SCOPE","openid profile")}
