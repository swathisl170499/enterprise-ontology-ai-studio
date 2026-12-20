"""Portable Turtle exports for the studio's ontology, shapes and provenance."""
import json
from urllib.parse import quote
from .catalog import TYPES, RELATIONS

PREFIX = """@prefix st: <urn:studio:ontology:> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix sh: <http://www.w3.org/ns/shacl#> .
@prefix prov: <http://www.w3.org/ns/prov#> .
"""

def literal(value, kind):
    if kind == "number":
        return json.dumps(str(float(value))) + "^^xsd:double"
    return json.dumps(str(value),ensure_ascii=False)

def ontology(schema=None):
    types, relations = schema or (TYPES, RELATIONS)
    lines = [PREFIX, "<urn:studio:ontology> a owl:Ontology ."]
    for type in types:
        lines.append(f"st:{type} a owl:Class .")
    fields = {field:kind for fields in types.values() for field,kind in fields.items()}
    for field,kind in fields.items():
        datatype = "xsd:double" if kind == "number" else "xsd:string"
        lines.append(f"st:{field} a owl:DatatypeProperty ; rdfs:range {datatype} .")
    for relation, (source,target) in relations.items():
        domain = (f"st:{source}" if isinstance(source,str) else
                  "[ a owl:Class ; owl:unionOf ( " + " ".join("st:"+s for s in source) + " ) ]")
        lines.append(f"st:{relation} a owl:ObjectProperty ; rdfs:domain {domain} ; rdfs:range st:{target} .")
    return "\n".join(lines) + "\n"

def shapes(schema=None):
    types, relations = schema or (TYPES, RELATIONS)
    lines = [PREFIX]
    for type, fields in types.items():
        constraints = []
        for field,kind in fields.items():
            datatype = "xsd:double" if kind == "number" else "xsd:string"
            extra = " ; sh:minInclusive 0" if kind == "number" else ""
            constraints.append(f"sh:property [ sh:path st:{field} ; sh:minCount 1 ; sh:maxCount 1 ; sh:datatype {datatype}{extra} ]")
        for relation,(source,target) in relations.items():
            allowed = source if isinstance(source,list) else [source]
            if type in allowed:
                extra = " ; sh:maxCount 1" if relation == "coveredBy" else ""
                constraints.append(f"sh:property [ sh:path st:{relation} ; sh:class st:{target}{extra} ]")
        suffix = " ; " + " ; ".join(constraints) if constraints else ""
        lines.append(f"st:{type}Shape a sh:NodeShape ; sh:targetClass st:{type}{suffix} .")
    return "\n".join(lines) + "\n"

def entity_uri(dataset_id, entity_id):
    return "<urn:studio:data:" + quote(dataset_id,safe="") + ":" + quote(entity_id,safe="") + ">"

def dataset_turtle(dataset, schema=None):
    types, _ = schema or (TYPES, RELATIONS)
    lines = [PREFIX]
    for entity in dataset.entities:
        uri = entity_uri(dataset.id,entity.id)
        lines.append(f"{uri} a st:{entity.type} ; rdfs:label {literal(entity.label,'string')} .")
        for field,value in entity.attributes.items():
            lines.append(f"{uri} st:{field} {literal(value,types[entity.type][field])} .")
    for edge in dataset.relations:
        lines.append(f"{entity_uri(dataset.id,edge.source)} st:{edge.relation} {entity_uri(dataset.id,edge.target)} .")
    return "\n".join(lines) + "\n"

def provenance(run):
    run_uri = "<urn:studio:run:" + quote(run["id"],safe="") + ">"
    source = "<urn:studio:dataset:" + quote(run["dataset_id"],safe="") + ">"
    scenario = "<urn:studio:scenario:" + quote(run["scenario_id"],safe="") + ">"
    result = (PREFIX + f"{source} a prov:Entity .\n{scenario} a prov:Entity .\n"
              + f"{run_uri} a prov:Activity ; prov:used {source}, {scenario} .\n")
    for finding in (run.get("result") or {}).get("findings",[]):
        uri = "<urn:studio:finding:" + quote(run["id"],safe="") + ":" + quote(finding["entity_id"],safe="") + ">"
        result += (f"{uri} a prov:Entity ; prov:wasGeneratedBy {run_uri} ; "
                   f"prov:wasDerivedFrom {entity_uri(run['dataset_id'],finding['entity_id'])} .\n")
    return result
