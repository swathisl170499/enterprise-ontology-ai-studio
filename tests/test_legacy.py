import json
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from studio import database,security,store,import_legacy
from studio.data import catalog

class LegacyTests(unittest.TestCase):
    def test_import_empty_tenant_only(self):
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,{
            "DATABASE_URL":"sqlite:///"+d+"/new.sqlite","STUDIO_ENV":"test","STUDIO_AUTH_MODE":"dev"}):
            source=d+"/old.sqlite"
            c=sqlite3.connect(source)
            c.executescript("""CREATE TABLE ontology_entries(kind TEXT,data TEXT);
                CREATE TABLE datasets(id TEXT,data TEXT); CREATE TABLE scenarios(id TEXT,data TEXT);
                CREATE TABLE runs(id TEXT,scenario_id TEXT,dataset_id TEXT,status TEXT,created TEXT,
                  finished TEXT,result TEXT,error TEXT);
                CREATE TABLE review_events(run_id TEXT,entity_id TEXT,decision TEXT,reason TEXT,created TEXT);""")
            scenario=catalog()[0]
            c.execute("INSERT INTO scenarios VALUES (?,?)",(scenario.id,scenario.model_dump_json()))
            c.commit();c.close()
            raw=import_legacy.load(source);import_legacy.prepare(raw)
            database.migrate()
            token=security.tenant_context.set("migration-test")
            try:
                import_legacy.apply(raw)
                self.assertIsNotNone(store.get("scenarios",scenario.id))
                with self.assertRaises(ValueError): import_legacy.apply(raw)
            finally: security.tenant_context.reset(token)
