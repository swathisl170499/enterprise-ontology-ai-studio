import os
import tempfile
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from studio.api import app
from studio.catalog import validate_dataset, validate_scenario
from studio.data import generate, catalog
from studio.engine import execute, matches
from studio.intelligence import suggest
from studio.models import Dataset, Entity, Relation, Rule

class DomainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        entities, relations, _ = generate()
        cls.data = Dataset(id="test",name="Test",entities=entities,relations=relations)

    def test_reproducible_dataset(self):
        self.assertEqual(len(self.data.entities),489)
        self.assertEqual(generate()[0],self.data.entities)

    def test_valid_relationships(self):
        validate_dataset(self.data.entities,self.data.relations)

    def test_invalid_relationship(self):
        with self.assertRaises(ValueError):
            validate_dataset(self.data.entities,[Relation(source="CLM-0001",target="INV-0001",relation="coveredBy")])

    def test_duplicate_ids(self):
        with self.assertRaises(ValueError):
            validate_dataset([self.data.entities[0]]*2,[])

    def test_inconsistent_policy_ratio(self):
        rows=[Entity(id="c",type="Claim",label="C",attributes={
            "amount":100,"limit_ratio":2,"missing_documents":0,"region":"EMEA"}),
            Entity(id="p",type="Policy",label="P",attributes={"limit":100})]
        with self.assertRaises(ValueError):
            validate_dataset(rows,[Relation(source="c",target="p",relation="coveredBy")])

    def test_scenarios_produce_evidence(self):
        for scenario in catalog():
            result=execute(scenario,self.data)
            self.assertGreater(result["scanned"],0)
            self.assertTrue(result["findings"])
            self.assertTrue(any(f["rules"] for f in result["findings"]))
            self.assertIn("model_score",result["findings"][0])

    def test_invalid_rule_field(self):
        scenario=catalog()[0]
        scenario.rules=[Rule(field="unknown",operator="gt",threshold=1,description="Invalid")]
        with self.assertRaises(ValueError): validate_scenario(scenario)

    def test_rule_boundaries(self):
        self.assertFalse(matches(1,"gt",1))
        self.assertTrue(matches(1,"gte",1))

class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{"STUDIO_DB":self.temp.name+"/test.sqlite"})
        self.env.start()
        self.client=TestClient(app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None,None,None)
        self.env.stop()
        self.temp.cleanup()

    def test_dashboard_and_graph(self):
        overview=self.client.get("/api/v1/overview").json()
        self.assertEqual(overview["entity_count"],489)
        graph=self.client.get("/api/v1/datasets/marsh-synthetic/schema-graph").json()
        self.assertEqual(len(graph["nodes"]),6)
        focus=self.client.get("/api/v1/datasets/marsh-synthetic/graph?focus=CLM-0001").json()
        self.assertEqual(focus["focus"],"CLM-0001")
        self.assertTrue(focus["edges"])
        self.assertEqual(self.client.get("/").status_code,200)

    def test_async_run_and_review_history(self):
        response=self.client.post("/api/v1/runs",json={"scenario_id":"invoice-control"})
        self.assertEqual(response.status_code,202)
        run_id=response.json()["id"]
        for _ in range(100):
            result=self.client.get("/api/v1/runs/"+run_id).json()
            if result["status"] in ("completed","failed"): break
            time.sleep(.1)
        self.assertEqual(result["status"],"completed")
        entity=result["result"]["findings"][0]["entity_id"]
        path=f"/api/v1/runs/{run_id}/reviews/{entity}"
        for decision in ("investigate","confirmed"):
            self.assertEqual(self.client.put(path,json={"decision":decision,"reason":"Checked source"}).status_code,200)
        self.assertEqual(len(self.client.get("/api/v1/runs/"+run_id).json()["reviews"]),2)

    def test_missing_and_invalid_inputs(self):
        self.assertEqual(self.client.post("/api/v1/runs",json={"scenario_id":"missing"}).status_code,404)
        self.assertEqual(self.client.get("/api/v1/datasets/missing/graph").status_code,404)
        self.assertEqual(self.client.post("/api/v1/datasets",json={
            "id":"bad","name":"Bad","entities":[{"id":"x","type":"Unknown","label":"X","attributes":{}}]
        }).status_code,422)

    def test_register_immutable_scenario(self):
        scenario=catalog()[0].model_dump()
        scenario["id"]="custom-test"
        self.assertEqual(self.client.post("/api/v1/scenarios",json=scenario).status_code,201)
        self.assertEqual(self.client.post("/api/v1/scenarios",json=scenario).status_code,409)

    def test_custom_ontology_to_execution(self):
        self.assertEqual(self.client.post("/api/v1/ontology/types",json={
            "name":"RiskEvent","fields":{"severity":"number","exposure":"number"}}).status_code,201)
        self.assertEqual(self.client.post("/api/v1/ontology/relations",json={
            "name":"impacts","source":"RiskEvent","target":"System"}).status_code,201)
        entities=[{"id":f"R-{i}","type":"RiskEvent","label":f"Event {i}",
                   "attributes":{"severity":i,"exposure":100+i*10}} for i in range(10)]
        entities.append({"id":"S-1","type":"System","label":"System","attributes":{}})
        dataset={"id":"risk-events","name":"Risk events","entities":entities,
                 "relations":[{"source":"R-9","target":"S-1","relation":"impacts"}]}
        self.assertEqual(self.client.post("/api/v1/datasets",json=dataset).status_code,201)
        scenario={"id":"risk-review","name":"Risk review","description":"Review risk events",
          "entity_type":"RiskEvent","feature_fields":["severity","exposure"],
          "rules":[{"field":"severity","operator":"gt","threshold":7,"description":"High severity"}]}
        self.assertEqual(self.client.post("/api/v1/scenarios",json=scenario).status_code,201)
        job=self.client.post("/api/v1/runs",json={"scenario_id":"risk-review","dataset_id":"risk-events"}).json()
        for _ in range(100):
            result=self.client.get("/api/v1/runs/"+job["id"]).json()
            if result["status"] in ("completed","failed"): break
            time.sleep(.1)
        self.assertEqual(result["status"],"completed")
        self.assertEqual(result["result"]["model_version"],"isolation-forest-dataset-v1")
        self.assertIn("RiskEvent",self.client.get("/api/v1/ontology/turtle").text)
        self.assertIn("sh:NodeShape",self.client.get("/api/v1/ontology/shapes").text)
        self.assertIn("prov:wasGeneratedBy",self.client.get("/api/v1/runs/"+job["id"]+"/provenance").text)
        self.assertIn("st:impacts",self.client.get("/api/v1/datasets/risk-events/turtle").text)

    def test_template_search(self):
        results=self.client.post("/api/v1/scenario-suggestions",json={"text":"invoice purchase order variance"}).json()
        self.assertEqual(results[0]["id"],"invoice-control")

if __name__ == "__main__":
    unittest.main()
