# Demonstration scenarios

All records are fictional and generated deterministically with seed 37.

| Scenario | Source records | Rules | Review evidence |
| --- | --- | --- | --- |
| Claims risk review | 240 claims, 12 policies | Amount-to-limit ratio above 1; at least 2 missing documents | Claim fields, policy link, rule result and model score |
| Invoice controls | 180 invoices | Order variance above 8%; duplicate count at least 2 | Invoice attributes and business unit |
| Transformation impact | 45 projects, 8 systems | Delay above 30 days; at least 5 dependencies | Project attributes and linked systems |

The dataset also includes four business units. The seeded exceptions are deliberately injected at regular intervals. These are demonstration data, not actual Marsh records or estimates of real incident rates.

## Extend the platform

1. Open Ontology explorer and select Extend ontology.
2. Register an entity type with numeric and text fields. Register relationships between types as needed.
3. Import a JSON dataset matching the registered types. See examples/enterprise-sample.json for the format.
4. In Scenario studio, create a scenario with a numeric rule and model features.
5. Select the dataset and scenario in Overview, then run it.
6. Inspect findings and record a reasoned review decision.

Custom definitions are immutable. Register a new name when changing a schema. The API accepts multiple rules and explicit feature fields in a scenario.

## Acceptance checks

- Invalid references and type mismatches are rejected.
- Duplicate dataset and scenario IDs are rejected.
- A run transitions from queued to running to completed or failed.
- Rule hits and model scores are recorded with source attributes and relationships.
- Review decisions append history without overwriting previous decisions.
