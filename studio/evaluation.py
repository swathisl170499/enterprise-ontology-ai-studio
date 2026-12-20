"""Evaluate an existing scoring pipeline against explicit, independently supplied labels."""
import hashlib
import json
from uuid import uuid4
from pydantic import Field, StrictBool
from sklearn.metrics import average_precision_score
from .models import Model
from . import service, store
from .catalog import registry
from .engine import execute

class EvaluationRequest(Model):
    dataset_id: str = Field(pattern=r"^[a-z0-9-]{1,60}$")
    scenario_id: str = Field(pattern=r"^[a-z0-9-]{1,60}$")
    label_source: str = Field(min_length=3,max_length=200)
    labels: dict[str, StrictBool] = Field(min_length=2,max_length=10000)

def confusion(rows, key, labels):
    tp=fp=tn=fn=0
    for row in rows:
        actual=labels[row["entity_id"]]; flag=row[key]
        if actual and flag: tp+=1
        elif flag: fp+=1
        elif actual: fn+=1
        else: tn+=1
    return {"tp":tp,"fp":fp,"tn":tn,"fn":fn,
        "precision":tp/(tp+fp) if tp+fp else None,
        "recall":tp/(tp+fn) if tp+fn else None,
        "false_positive_rate":fp/(fp+tn) if fp+tn else None}

def evaluate(body):
    dataset=service.get_dataset(body.dataset_id)
    scenario=service.get_scenario(body.scenario_id)
    result=execute(scenario,dataset,registry(),include_scores=True)
    scores=result.get("scores",[])
    ids={r["entity_id"] for r in scores}
    if set(body.labels)-ids: raise ValueError("Labels include IDs outside the scenario entity type")
    rows=[r for r in scores if r["entity_id"] in body.labels]
    if len(rows)<2: raise ValueError("At least two labelled records are required")
    model_available=result["model_version"] not in {"rules-only-insufficient-samples","no-records"}
    both_classes=len(set(body.labels.values()))==2
    ap=float(average_precision_score([body.labels[r["entity_id"]] for r in rows],
              [r["anomaly_score"] for r in rows])) if model_available and both_classes else None
    output={"dataset_id":body.dataset_id,"scenario_id":body.scenario_id,
        "label_source":body.label_source,"label_count":len(rows),"population":len(scores),
        "coverage":len(rows)/len(scores) if scores else 0,"model_version":result["model_version"],
        "model":confusion(rows,"model_flag",body.labels) if model_available else None,
        "rules":confusion(rows,"rule_flag",body.labels),"average_precision":ap,
        "labels_sha256":hashlib.sha256(json.dumps(body.labels,sort_keys=True).encode()).hexdigest(),
        "warning":"Dataset-fitted models use the evaluation population for fitting; results are exploratory."
            if result["model_version"]=="isolation-forest-dataset-v1" else
            "Metrics describe supplied labels only. Use independent, time-separated labels for acceptance."}
    id=uuid4().hex
    store.save_evaluation(id,output)
    return {"id":id,**output}
