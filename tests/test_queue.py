import os
import tempfile
import unittest
from unittest.mock import patch
from studio import database,store,security

class QueueTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{"DATABASE_URL":"sqlite:///"+self.temp.name+"/queue.sqlite",
                                         "STUDIO_ENV":"test","STUDIO_AUTH_MODE":"dev"})
        self.env.start()
        database.migrate()
    def tearDown(self):
        self.env.stop();self.temp.cleanup()
    def test_idempotency_and_fencing(self):
        rid=store.enqueue("scenario","dataset",idempotency_key="request-1")
        self.assertEqual(rid,store.enqueue("scenario","dataset",idempotency_key="request-1"))
        with self.assertRaises(ValueError): store.enqueue("different","dataset",idempotency_key="request-1")
        job=store.claim()
        self.assertEqual(job["id"],rid)
        self.assertTrue(store.renew(job))
        self.assertFalse(store.finish(rid,{"scanned":0},job={**job,"token":"stale"}))
        self.assertTrue(store.finish(rid,{"scanned":0},job=job))
        self.assertIsNone(store.claim())
    def test_tenant_scope(self):
        a=security.tenant_context.set("tenant-a")
        try: rid=store.enqueue("s","d")
        finally: security.tenant_context.reset(a)
        b=security.tenant_context.set("tenant-b")
        try: self.assertIsNone(store.run(rid))
        finally: security.tenant_context.reset(b)
