"""Real PostgreSQL integration tests, enabled by the CI database service."""
import os
import unittest
from unittest.mock import patch
from uuid import uuid4
from sqlalchemy import select
from studio import database as db, security, store, service
from studio.migrate import grant_runtime_role
from studio.models import RunRequest

ADMIN=os.getenv("STUDIO_TEST_POSTGRES_ADMIN_URL")

@unittest.skipUnless(ADMIN,"PostgreSQL integration URL not configured")
class PostgresTests(unittest.TestCase):
    def test_rls_queue_and_grants(self):
        from sqlalchemy.engine import make_url
        with patch.dict(os.environ,{"DATABASE_URL":ADMIN,"STUDIO_ENV":"test","STUDIO_AUTH_MODE":"dev"}):
            with db.engine().begin() as c:
                c.exec_driver_sql("CREATE ROLE studio_test_app LOGIN PASSWORD 'test-only' NOSUPERUSER NOBYPASSRLS")
            db.migrate();grant_runtime_role("studio_test_app")
            url=make_url(ADMIN).set(username="studio_test_app",password="test-only").render_as_string(hide_password=False)
            with patch.dict(os.environ,{"DATABASE_URL":url}):
                t=security.tenant_context.set("pg-"+uuid4().hex[:12])
                try:
                    service.seed()
                    rid=service.submit(RunRequest(scenario_id="invoice-control"),"pg-test")
                    self.assertEqual(rid,service.submit(RunRequest(scenario_id="invoice-control"),"pg-test"))
                    self.assertTrue(service.process_one())
                    self.assertEqual(store.run(rid)["status"],"completed")
                    second=security.tenant_context.set("other-tenant")
                    try:
                        self.assertIsNone(store.run(rid))
                        # An unfiltered SQL query must also be constrained by PostgreSQL RLS.
                        with db.transaction() as c:
                            self.assertEqual(c.execute(select(db.datasets)).all(),[])
                    finally: security.tenant_context.reset(second)
                finally: security.tenant_context.reset(t)
