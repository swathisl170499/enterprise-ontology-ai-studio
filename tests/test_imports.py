import base64
import io
import unittest
from openpyxl import Workbook
from unittest.mock import patch
from studio import imports
from studio.catalog import TYPES, RELATIONS
from studio.models import ImportRequest

class ImportTests(unittest.TestCase):
    def setUp(self):
        self.registry=patch("studio.imports.registry",return_value=(TYPES,RELATIONS))
        self.registry.start()
        self.addCleanup(self.registry.stop)
    def request(self,data,format):
        return ImportRequest(id="import-test",name="Import",format=format,
            content_base64=base64.b64encode(data).decode(),entity_type="Invoice",
            id_column="id",label_column="label",mapping={"amount":"amount","order_variance":"variance","duplicate_count":"count"})

    def test_csv(self):
        data=b"id,label,amount,variance,count\nI-1,Invoice 1,120,0.12,1\n"
        result=imports.convert(self.request(data,"csv"))
        self.assertEqual(result.entities[0].attributes["amount"],120)

    def test_excel_formula_rejected(self):
        book=Workbook();sheet=book.active
        sheet.append(["id","label","amount","variance","count"])
        sheet.append(["I-1","Invoice","=1+1",0,1])
        buf=io.BytesIO();book.save(buf)
        with self.assertRaises(ValueError): imports.convert(self.request(buf.getvalue(),"xlsx"))

    def test_mapping_validation(self):
        req=self.request(b"id,label\nI-1,Invoice\n","csv")
        with self.assertRaises(ValueError): imports.convert(req)
