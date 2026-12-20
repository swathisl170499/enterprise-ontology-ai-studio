import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from studio.api import app
from studio import knowledge

class KnowledgeTests(unittest.TestCase):
    def test_tenant_scoped_search_and_citations(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,{
            "STUDIO_ENV":"test","STUDIO_AUTH_MODE":"dev","STUDIO_DB":directory+"/test.sqlite",
            "DATABASE_URL":"sqlite:///"+directory+"/test.sqlite"}):
            with TestClient(app) as c:
                r=c.post("/api/v1/knowledge/documents",json={"id":"policy","title":"Claims policy",
                    "source":"Synthetic policy","format":"text",
                    "content":"Claims exceeding the policy limit require a specialist review."})
                self.assertEqual(r.status_code,201)
                results=c.post("/api/v1/knowledge/search",json={"query":"policy limit claims"}).json()
                self.assertEqual(results[0]["citation"],"policy:0")
                with patch("studio.llm.enabled",return_value=True), patch("studio.llm.complete_json",
                    return_value={"answer":"Review the claim.","citations":["policy:0"]}):
                    answer=c.post("/api/v1/knowledge/answer",json={"query":"policy limit"}).json()
                    self.assertEqual(answer["citations"],["policy:0"])
                with patch("studio.llm.enabled",return_value=True), patch("studio.llm.complete_json",
                    return_value={"answer":"Unsupported","citations":["invented:0"]}):
                    self.assertEqual(c.post("/api/v1/knowledge/answer",json={"query":"policy limit"}).status_code,422)
