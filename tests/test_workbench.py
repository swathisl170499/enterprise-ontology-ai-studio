import json
import os
import tempfile
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from studio.api import app
from studio import mapping
from studio.evaluation import confusion

FIELDS={"id":"$.id","label":"$.label","amount":"$.total",
        "order_variance":"$.variance","duplicate_count":"$.count"}
SOURCE={"invoices":[{"id":"A","label":"Normal","total":120,"variance":0.01,"count":1},
                    {"id":"B","label":"Review","total":240,"variance":0.2,"count":2}]}

def spec(**changes):
    return {"format":"json","source":json.dumps(SOURCE),"records_path":"$.invoices",
            "entity_type":"Invoice","mapping":FIELDS,**changes}

class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{"STUDIO_DB":os.path.join(self.tmp.name,"studio.sqlite"),
                                         "DATABASE_URL":"sqlite:///"+os.path.join(self.tmp.name,"studio.sqlite")})
        self.env.start()
        self.client=TestClient(app)
        self.client.__enter__()
    def tearDown(self):
        self.client.__exit__(None,None,None)
        self.env.stop()
        self.tmp.cleanup()
    def post(self,path,body):
        return self.client.post("/api/v1"+path,json=body)
    def test_preview_publish_lineage_pipeline(self):
        r=self.post("/mapping/preview",spec())
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["valid"],2)
        r=self.post("/mapping/publish",{"spec":spec(),"dataset_id":"mapped-test","name":"Mapped test"})
        self.assertEqual(r.status_code,201,r.text)
        lineage=self.client.get("/api/v1/mapping/lineage/mapped-test").json()
        self.assertEqual(lineage["mapping"],FIELDS)
        pipeline=self.client.get("/api/v1/pipeline/mapped-test").json()
        self.assertEqual(pipeline["entities"],2)
        self.assertIsNone(pipeline["latest_run"])
        self.assertEqual(self.post("/mapping/publish",{"spec":spec(),"dataset_id":"mapped-test","name":"Duplicate"}).status_code,409)
    def test_bad_paths_and_values_cannot_publish(self):
        broken=spec(mapping={**FIELDS,"amount":"$.missing"})
        report=self.post("/mapping/preview",broken).json()
        self.assertEqual(report["rejected"],2)
        self.assertEqual(report["coverage"]["amount"],0)
        self.assertEqual(self.post("/mapping/publish",{"spec":broken,"dataset_id":"bad","name":"Bad"}).status_code,422)
        self.assertEqual(self.post("/mapping/preview",spec(mapping={**FIELDS,"amount":"$..total"})).status_code,422)
    def test_xml_and_unsafe_xml(self):
        xml='<Invoices><Invoice id="A"><Label>Test</Label><Total>12</Total><Variance>0.1</Variance><Count>1</Count></Invoice></Invoices>'
        body=spec(format="xml",source=xml,records_path="Invoice",
                  mapping={"id":"@id","label":"Label","amount":"Total","order_variance":"Variance","duplicate_count":"Count"})
        r=self.post("/mapping/preview",body)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["valid"],1)
        body["source"]='<!DOCTYPE a [<!ENTITY x "x">]><a>&x;</a>'
        self.assertEqual(self.post("/mapping/preview",body).status_code,422)
    def test_suggestions_and_checks(self):
        r=self.post("/mapping/suggestions",spec())
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["id"],["$.id"])
        r=self.post("/acceptance-checks",{})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()["passed"],r.json()["total"])
    def test_evaluation_and_invalid_labels(self):
        body={"dataset_id":"marsh-synthetic","scenario_id":"invoice-control",
              "label_source":"Synthetic test","labels":{"INV-0001":True,"INV-0002":False}}
        r=self.post("/model-evaluations",body)
        self.assertEqual(r.status_code,201,r.text)
        self.assertEqual(r.json()["rules"]["tp"],1)
        self.assertEqual(r.json()["rules"]["tn"],1)
        self.assertEqual(len(self.client.get("/api/v1/model-evaluations").json()),1)
        body["labels"]["UNKNOWN"]=True
        self.assertEqual(self.post("/model-evaluations",body).status_code,422)
    def test_confusion_undefined_metrics(self):
        m=confusion([{"entity_id":"A","flag":False}],"flag",{"A":False})
        self.assertIsNone(m["precision"])
        self.assertIsNone(m["recall"])
