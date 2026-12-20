"""Versioned contracts shared by the registry, executor and HTTP API."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

class Entity(Model):
    id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    type: str
    label: str
    attributes: dict[str, str | float | int | bool | None]

class Relation(Model):
    source: str
    target: str
    relation: str

class Rule(Model):
    field: str
    operator: Literal["gt", "gte", "eq", "lt"]
    threshold: float
    description: str

class Scenario(Model):
    id: str = Field(pattern=r"^[a-z0-9-]{1,60}$")
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(max_length=250)
    entity_type: str
    feature_fields: list[str] = Field(min_length=1, max_length=12)
    rules: list[Rule] = Field(min_length=1, max_length=12)
    version: int = Field(default=1, ge=1)

class RunRequest(Model):
    scenario_id: str
    dataset_id: str = "marsh-synthetic"

class Decision(Model):
    decision: Literal["investigate", "confirmed", "dismissed"]
    reason: str = Field(min_length=1, max_length=1000)
    @model_validator(mode="after")
    def nonblank(self):
        if not self.reason.strip():
            raise ValueError("Reason is required")
        return self

class Dataset(Model):
    id: str = Field(pattern=r"^[a-z0-9-]{1,60}$")
    name: str = Field(min_length=1, max_length=80)
    entities: list[Entity] = Field(min_length=1, max_length=10000)
    relations: list[Relation] = Field(default_factory=list, max_length=50000)

class Review(Model):
    decision: Literal["investigate", "confirmed", "dismissed"]
    reason: str = Field(min_length=1, max_length=1000)

class OntologyType(Model):
    name: str = Field(pattern=r"^[A-Z][A-Za-z0-9]{0,39}$")
    fields: dict[str, Literal["number","string"]] = Field(min_length=1,max_length=20)
    @model_validator(mode="after")
    def valid_fields(self):
        import re
        if any(not re.fullmatch(r"[a-z][A-Za-z0-9_]{0,39}",f) for f in self.fields):
            raise ValueError("Invalid field name")
        return self

class OntologyRelation(Model):
    name: str = Field(pattern=r"^[a-z][A-Za-z0-9]{0,39}$")
    source: str
    target: str

class ImportRequest(Model):
    id: str = Field(pattern=r"^[a-z0-9-]{1,60}$")
    name: str = Field(min_length=1,max_length=80)
    format: Literal["csv","xlsx"]
    content_base64: str = Field(max_length=7_000_000)
    entity_type: str
    id_column: str
    label_column: str
    mapping: dict[str,str]

class ProposalRequest(Model):
    requirement: str = Field(min_length=10,max_length=2000)

class KnowledgeDocument(Model):
    id: str = Field(pattern=r"^[a-z0-9-]{1,60}$")
    title: str = Field(min_length=1,max_length=160)
    source: str = Field(min_length=1,max_length=200)
    format: Literal["text","pdf"]
    content: str = Field(min_length=1,max_length=7_000_000)

class KnowledgeQuery(Model):
    query: str = Field(min_length=3,max_length=500)
    limit: int = Field(default=5,ge=1,le=10)
