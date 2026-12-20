import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from studio.api import app

class ProposalTests(unittest.TestCase):
    def test_draft_is_validated_and_not_saved(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,{
            "STUDIO_ENV":"test","STUDIO_AUTH_MODE":"dev","DATABASE_URL":"sqlite:///"+directory+"/test.sqlite",
            "LLM_BASE_URL":"http://localhost:1234/v1","LLM_MODEL":"test"}):
            with TestClient(app) as c, patch("studio.llm.complete_json",return_value={
                "name":"Review","description":"Review high value claims","entity_type":"Claim",
                "feature_fields":["amount"],"rules":[{"field":"amount","operator":"gt",
                "threshold":1000,"description":"High amount"}]}):
                before=len(c.get("/api/v1/scenarios").json())
                result=c.post("/api/v1/scenario-proposals",json={"requirement":"Review high value claims"})
                self.assertEqual(result.status_code,200)
                self.assertEqual(len(c.get("/api/v1/scenarios").json()),before)
