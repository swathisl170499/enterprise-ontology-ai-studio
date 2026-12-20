"""Explicit domain schema and relationship constraints."""
TYPES = {
    "Claim": {"amount":"number", "limit_ratio":"number", "missing_documents":"number", "region":"string"},
    "Policy": {"limit":"number"},
    "Invoice": {"amount":"number", "order_variance":"number", "duplicate_count":"number"},
    "Project": {"budget":"number", "delay_days":"number", "dependency_count":"number"},
    "BusinessUnit": {}, "System": {},
}
RELATIONS = {"coveredBy": ("Claim","Policy"), "ownedBy": (["Claim","Invoice","Project"],"BusinessUnit"),
             "dependsOn": ("Project","System")}

def registry():
    from . import store
    types = {k:dict(v) for k,v in TYPES.items()}
    relations = dict(RELATIONS)
    for kind, entry in store.ontology_entries():
        if kind == "type": types[entry["name"]] = entry["fields"]
        else: relations[entry["name"]] = (entry["source"],entry["target"])
    return types, relations

def validate_dataset(entities, relations, schema=None):
    types, relations_schema = schema or (TYPES, RELATIONS)
    by_id = {e.id:e for e in entities}
    if len(by_id) != len(entities):
        raise ValueError("Entity IDs must be unique")
    for e in entities:
        if e.type not in types:
            raise ValueError(f"Unknown type {e.type}")
        for name, kind in types[e.type].items():
            value = e.attributes.get(name)
            if kind == "number" and (isinstance(value,bool) or not isinstance(value,(int,float))):
                raise ValueError(f"{e.id}: numeric field {name} required")
            if kind == "number" and value < 0:
                raise ValueError(f"{e.id}: {name} cannot be negative")
            if name in {"missing_documents","duplicate_count","delay_days","dependency_count"} and int(value) != value:
                raise ValueError(f"{e.id}: {name} must be an integer")
            if kind == "string" and not isinstance(value,str):
                raise ValueError(f"{e.id}: string field {name} required")
        if set(e.attributes) - set(types[e.type]):
            raise ValueError(f"{e.id}: unknown attributes")
    seen = set()
    covered = set()
    for r in relations:
        key = (r.source,r.target,r.relation)
        if key in seen: raise ValueError("Duplicate relationship")
        seen.add(key)
        if r.source not in by_id or r.target not in by_id or r.relation not in relations_schema:
            raise ValueError("Unknown relationship or endpoint")
        source, target = relations_schema[r.relation]
        allowed = source if isinstance(source,list) else [source]
        if by_id[r.source].type not in allowed or by_id[r.target].type != target:
            raise ValueError("Relationship type mismatch")
        if r.relation == "coveredBy":
            if r.source in covered: raise ValueError("A claim may link to only one policy in this demo")
            covered.add(r.source)
            limit = by_id[r.target].attributes["limit"]
            claim = by_id[r.source].attributes
            if limit <= 0 or abs(claim["amount"]/limit - claim["limit_ratio"]) > .0002:
                raise ValueError(f"{r.source}: limit ratio does not match linked policy")
    return by_id

def validate_scenario(s, schema=None):
    types, _ = schema or (TYPES, RELATIONS)
    fields = types.get(s.entity_type)
    if not fields: raise ValueError("Scenario requires a type with numeric fields")
    requested = s.feature_fields + [r.field for r in s.rules]
    if any(fields.get(f) != "number" for f in requested):
        raise ValueError("Rules and features must refer to numeric fields of the entity type")
    if len(set(s.feature_fields)) != len(s.feature_fields):
        raise ValueError("Duplicate feature")
