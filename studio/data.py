"""Reproducible synthetic data. All identifiers and amounts are fictional."""
import random
from .models import Entity, Relation, Rule, Scenario

def catalog():
    scenarios = [
        Scenario(id="claims-review", name="Claims risk review", entity_type="Claim",
            description="Identify claims requiring coverage or documentation review.",
            feature_fields=["amount", "limit_ratio", "missing_documents"],
            rules=[Rule(field="limit_ratio", operator="gt", threshold=1,
                        description="Requested amount exceeds policy limit"),
                   Rule(field="missing_documents", operator="gte", threshold=2,
                        description="Two or more documents are missing")]),
        Scenario(id="invoice-control", name="Invoice controls", entity_type="Invoice",
            description="Screen invoices for unusually high amounts and mismatched orders.",
            feature_fields=["amount", "order_variance", "duplicate_count"],
            rules=[Rule(field="order_variance", operator="gt", threshold=0.08,
                        description="Invoice differs from purchase order by more than 8%"),
                   Rule(field="duplicate_count", operator="gte", threshold=2,
                        description="Repeated supplier invoice reference")]),
        Scenario(id="change-impact", name="Transformation impact", entity_type="Project",
            description="Review delivery risk and shared platform dependencies.",
            feature_fields=["budget", "delay_days", "dependency_count"],
            rules=[Rule(field="delay_days", operator="gt", threshold=30,
                        description="Delivery delay exceeds 30 days"),
                   Rule(field="dependency_count", operator="gte", threshold=5,
                        description="High dependency concentration")]),
    ]
    return scenarios

def generate(seed=37):
    rng = random.Random(seed)
    entities, edges, training = [], [], {}
    def add(id, type, label, **attrs):
        entities.append(Entity(id=id, type=type, label=label, attributes=attrs))
    def link(source, target, relation):
        edges.append(Relation(source=source, target=target, relation=relation))
    for i, name in enumerate(["Commercial", "Specialty", "Marine", "Property"]):
        add(f"BU-{i}", "BusinessUnit", name)
    for i in range(12):
        add(f"POL-{i:03}", "Policy", f"Policy {i+1:02}", limit=round(rng.uniform(15000, 150000), 2))
    policies = {e.id: e for e in entities if e.type == "Policy"}
    training["Claim"], training["Invoice"], training["Project"] = [], [], []
    for i in range(240):
        pid = f"POL-{i%12:03}"
        limit = policies[pid].attributes["limit"]
        ratio = rng.uniform(.04, .77)
        missing = rng.choices([0, 1], [9, 1])[0]
        if i % 19 == 0: ratio, missing = rng.uniform(1.15, 1.6), 2
        amount = round(limit * ratio, 2)
        cid = f"CLM-{i+1:04}"
        add(cid, "Claim", f"Claim {i+1:04}", amount=amount, limit_ratio=round(amount/limit, 4),
            missing_documents=missing, region=rng.choice(["EMEA", "APAC", "Americas"]))
        link(cid, pid, "coveredBy"); link(cid, f"BU-{i%4}", "ownedBy")
        # Independent normal samples for model fitting.
        r = rng.uniform(.04, .77)
        training["Claim"].append([limit*r, r, rng.choices([0,1],[9,1])[0]])
    for i in range(180):
        order = rng.uniform(500, 18000)
        variance = rng.uniform(0, .035)
        dup = 1
        if i % 23 == 0: variance, dup = rng.uniform(.12,.3), 2
        iid = f"INV-{i+1:04}"
        add(iid, "Invoice", f"Invoice {i+1:04}", amount=round(order*(1+variance),2),
            order_variance=round(variance,4), duplicate_count=dup)
        link(iid, f"BU-{i%4}", "ownedBy")
        normal = rng.uniform(500,18000)
        training["Invoice"].append([normal*(1+rng.uniform(0,.035)), rng.uniform(0,.035), 1])
    for i in range(8):
        add(f"SYS-{i}", "System", ["Document service","Identity service","Data platform","Workflow API",
            "Policy store","Analytics service","Payment gateway","Search index"][i])
    for i in range(45):
        delay, deps = rng.randint(0, 18), rng.randint(1,3)
        if i % 11 == 0: delay, deps = rng.randint(35,65), 6
        pid = f"PRJ-{i+1:03}"
        add(pid, "Project", f"Transformation {i+1:02}", budget=round(rng.uniform(50000,500000),2),
            delay_days=delay, dependency_count=deps)
        link(pid, f"BU-{i%4}", "ownedBy")
        for k in range(deps): link(pid, f"SYS-{(i+k)%8}", "dependsOn")
        training["Project"].append([rng.uniform(50000,500000), rng.randint(0,18), rng.randint(1,3)])
    return entities, edges, training
