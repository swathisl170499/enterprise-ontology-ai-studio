import os
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from studio.api import app
from studio import config,security

class SecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.key=rsa.generate_private_key(public_exponent=65537,key_size=2048)

    def test_production_rejects_unsafe_configuration(self):
        with patch.dict(os.environ,{"STUDIO_ENV":"production","STUDIO_AUTH_MODE":"dev"},clear=False):
            with self.assertRaises(RuntimeError): config.validate()

    def test_oidc_rbac_and_tenant_isolation(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,{
            "STUDIO_ENV":"test","STUDIO_AUTH_MODE":"oidc","STUDIO_DB":directory+"/test.sqlite",
            "DATABASE_URL":"sqlite:///"+directory+"/test.sqlite","STUDIO_EMBEDDED_WORKER":"true",
            "OIDC_ISSUER":"https://issuer.test/","OIDC_AUDIENCE":"studio",
            "OIDC_JWKS_URL":"https://issuer.test/keys"}), patch("studio.security.jwks_client") as jwks:
            jwks.return_value.get_signing_key_from_jwt.return_value=SimpleNamespace(key=self.key.public_key())
            def headers(tenant,roles,aud="studio"):
                now=int(time.time())
                token=jwt.encode({"sub":"user-1","tenant_id":tenant,"roles":roles,"iss":"https://issuer.test/",
                    "aud":aud,"iat":now,"exp":now+300},self.key,algorithm="RS256")
                return {"Authorization":"Bearer "+token}
            with TestClient(app) as client:
                a=headers("tenant-a",["admin"]); b=headers("tenant-b",["admin"])
                self.assertEqual(client.get("/api/v1/datasets").status_code,401)
                self.assertEqual(client.get("/api/v1/datasets",headers=headers("tenant-a",["viewer"],"wrong")).status_code,401)
                self.assertEqual(client.post("/api/v1/workspace/bootstrap",headers=headers("tenant-a",["editor"])).status_code,403)
                self.assertEqual(client.post("/api/v1/workspace/bootstrap",headers=a).status_code,201)
                self.assertEqual(client.get("/api/v1/datasets",headers=b).json(),[])
                self.assertEqual(client.get("/api/v1/datasets/marsh-synthetic/graph",headers=b).status_code,404)
                self.assertEqual(client.get("/api/v1/audit",headers=headers("tenant-a",["viewer"])).status_code,403)
                events=client.get("/api/v1/audit",headers=a).json()
                self.assertTrue(any(e["actor"]=="user-1" for e in events))
                self.assertEqual(client.post("/api/v1/workspace/bootstrap",headers=b).status_code,201)
                self.assertEqual(client.get("/api/v1/audit",headers=b).status_code,200)
