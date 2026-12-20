"""Deterministic rules plus an independently fitted synthetic anomaly baseline."""
from functools import lru_cache
import numpy as np
from sklearn.ensemble import IsolationForest
from .data import generate
from .catalog import validate_dataset, validate_scenario

MODEL_VERSION = "isolation-forest-synthetic-v1"

@lru_cache(maxsize=1)
def training_data():
    return generate()[2]

@lru_cache(maxsize=32)
def baseline(entity_type, fields):
    training = training_data()
    default = {"Claim":["amount","limit_ratio","missing_documents"],
               "Invoice":["amount","order_variance","duplicate_count"],
               "Project":["budget","delay_days","dependency_count"]}
    rows = training[entity_type]
    indices = [default[entity_type].index(f) for f in fields]
    x = np.asarray(rows,dtype=float)[:,indices]
    return IsolationForest(n_estimators=100, contamination=.05, random_state=37).fit(x)

def matches(value, op, threshold):
    return {"gt":lambda: value > threshold, "gte":lambda: value >= threshold,
            "eq":lambda: value == threshold, "lt":lambda: value < threshold}[op]()

def execute(scenario, dataset, schema=None, include_scores=False):
    validate_scenario(scenario,schema)
    by_id = validate_dataset(dataset.entities, dataset.relations,schema)
    records = [e for e in dataset.entities if e.type == scenario.entity_type]
    if not records: return {"scanned":0, "findings":[], "model_version":"no-records"}
    default_fields = {"Claim":["amount","limit_ratio","missing_documents"],
                      "Invoice":["amount","order_variance","duplicate_count"],
                      "Project":["budget","delay_days","dependency_count"]}
    fields = tuple(scenario.feature_fields)
    values = [[e.attributes[f] for f in fields] for e in records]
    if scenario.entity_type in default_fields and all(f in default_fields[scenario.entity_type] for f in fields):
        estimator = baseline(scenario.entity_type, fields)
        scores = estimator.decision_function(values)
        model_version = MODEL_VERSION
    elif len(records) >= 8:
        # New ontology types use a transductive, dataset-fitted baseline.
        estimator = IsolationForest(n_estimators=100, contamination=.05, random_state=37).fit(values)
        scores = estimator.decision_function(values)
        model_version = "isolation-forest-dataset-v1"
    else:
        scores = np.zeros(len(records))
        model_version = "rules-only-insufficient-samples"
    neighbors = {}
    for edge in dataset.relations:
        neighbors.setdefault(edge.source, []).append({"relation":edge.relation,"entity_id":edge.target,
                                                       "label":by_id[edge.target].label})
    findings, scored = [], []
    for entity, score in zip(records, scores):
        hits = [{"description":r.description,"field":r.field,"actual":entity.attributes[r.field],
                 "operator":r.operator,"threshold":r.threshold} for r in scenario.rules
                if matches(entity.attributes[r.field],r.operator,r.threshold)]
        if include_scores:
            scored.append({"entity_id":entity.id,"anomaly_score":-float(score),
                           "model_flag":bool(score < 0),"rule_flag":bool(hits)})
        if hits or score < 0:
            findings.append({"entity_id":entity.id, "label":entity.label, "type":entity.type,
                "attributes":entity.attributes, "rules":hits, "model_score":round(float(score),5),
                "model_flag":bool(score < 0), "neighbors":neighbors.get(entity.id,[]),
                "priority":"High" if hits else "Review"})
    findings.sort(key=lambda f:(f["priority"] != "High", f["model_score"]))
    result = {"scanned":len(records),"findings":findings,"model_version":model_version}
    if include_scores: result["scores"] = scored
    return result
