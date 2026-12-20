"""Deterministic acceptance fixtures for mapping and scenario execution."""
import json
from . import mapping
from .models import Dataset, Entity
from .data import catalog
from .engine import execute
from .catalog import TYPES, RELATIONS

def run():
    source={"invoices":[{"id":"A","label":"Invoice A","amount":100,"order_variance":0.01,"duplicate_count":1},
                        {"id":"B","label":"Invoice B","amount":300,"order_variance":0.2,"duplicate_count":2}]}
    paths={k:"$."+k for k in source["invoices"][0]}
    def spec(data, mapping_paths=paths):
        return mapping.MappingSpec(format="json",source=json.dumps(data),records_path="$.invoices",
                                   entity_type="Invoice",mapping=mapping_paths)
    checks=[]
    def check(name,fn):
        try: ok=bool(fn())
        except (ValueError,KeyError): ok=False
        checks.append({"name":name,"passed":ok})
    check("Valid nested source",lambda:mapping.preview(spec(source))[0]["valid"]==2)
    check("Missing source field rejected",lambda:mapping.preview(spec(source,{**paths,"amount":"$.missing"}))[0]["rejected"]==2)
    check("Invalid numeric value rejected",lambda:mapping.preview(spec({"invoices":[{**source["invoices"][0],"amount":"bad"}]}))[0]["rejected"]==1)
    check("Duplicate IDs rejected",lambda:mapping.preview(spec({"invoices":[source["invoices"][0]]*2}))[0]["rejected"]==1)
    check("Unsafe XML rejected",lambda:unsafe_xml_rejected())
    entities=[Entity(id=r["id"],type="Invoice",label=r["label"],
                     attributes={k:r[k] for k in TYPES["Invoice"]}) for r in source["invoices"]]
    dataset=Dataset(id="check",name="Acceptance fixture",entities=entities)
    def rules_correct():
        result=execute(catalog()[1],dataset,(TYPES,RELATIONS),include_scores=True)
        return {r["entity_id"] for r in result["scores"] if r["rule_flag"]}=={"B"}
    check("Invoice rule evidence matches expected cases",rules_correct)
    return {"passed":sum(c["passed"] for c in checks),"total":len(checks),"checks":checks}

def unsafe_xml_rejected():
    spec=mapping.MappingSpec(format="xml",source='<!DOCTYPE a [<!ENTITY x "bad">]><a>&x;</a>',
        records_path=".",entity_type="Invoice",mapping={k:"X" for k in ["id","label","amount","order_variance","duplicate_count"]})
    try: mapping.preview(spec)
    except ValueError: return True
    return False
