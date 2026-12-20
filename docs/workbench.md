# Mapping and scoring walkthrough

## Try the workflow

1. Start the local stack with `docker compose up --build` from the folder containing `compose.yml`. Open http://localhost:8000.
2. Open **Mapping workbench** and select **Load JSON example**. The record path selects the array. Field paths are relative to each record.
3. Change the amount path to `$.missing` and select **Validate mapping**. Coverage and rejected rows show the failure. Restore `$.amount` and validate again.
4. Enter a new dataset ID and name, then publish. Publishing repeats validation and refuses any rejected rows. The source fingerprint and mapping are saved with the dataset.
5. Select **Inspect lineage** to see the mapping snapshot and mapped attributes. Use **Processing dashboard** to inspect dataset stages.
6. In **Overview**, choose the published dataset and **Invoice controls**, then run the scenario. Open the run to inspect findings and record reviews.
7. In **Model evaluation**, load synthetic invoice labels and evaluate. For real assessment, select the correct dataset and scenario and supply independently reviewed labels.
8. Run **Acceptance tests** for deterministic fixture checks.

## Path syntax

JSON record paths support `$`, `$.invoices`, nested names and numeric indexes such as `$.payload.invoices`. Field paths use the same syntax relative to a record. Wildcards, filters and expressions are unsupported.

XML record paths are relative to the document root, for example `Invoice` for `<Invoices><Invoice>…`. Use `.` for the root itself. Field paths support child names separated by / and a final attribute such as `@id` or `Header/@id`. Namespaces and XPath predicates are unsupported. XML entity expansion is disabled.

Upload a CSV or XLSX mapping sheet with `target,path` headers to populate field paths. See [mapping template](../examples/mapping-template.csv). The JSON and XML examples are in [examples](../examples). The source document limit is 2 million characters and 10,000 records. Preview shows up to 20 rows and 100 rejected rows. Coverage counts nonempty values, including values that fail type validation.

Name suggestions use the first record. Optional AI suggestions send field names and paths to the configured model, with no source values. A user must review suggestions and validate before publishing. AI is disabled unless the approved model endpoint is configured.

## Processing and lineage

The processing dashboard shows the persisted state for the selected dataset and its latest run. It does not claim live connector ingestion. Mapping snapshots are available only for datasets published through the workbench. Source documents are not retained by this workflow. A fingerprint can be used to compare a source document with the original. Keep the original in an approved source system if required.

The lineage graph shows immediate entity relationships. The current document mapper publishes one entity type per dataset and does not create relationships. Use the structured dataset import API for relationships. Existing seeded datasets include graph edges.

## Evaluation limits

The anomaly score is the negative of the Isolation Forest decision function in evaluation, so higher values indicate more unusual records. Run findings retain the original decision function, where lower values are more unusual and negative values are flagged. Neither value is a probability.

Evaluation computes confusion matrices, precision, recall, false positive rate and average precision on the supplied labels. Undefined metrics are shown as unavailable. Average precision requires both label classes. Labels must refer to entities of the selected scenario type. Unlabelled records are excluded and coverage is reported. The synthetic example labels correspond to deliberately injected invoice cases and are not evidence of real-world accuracy.

For operational acceptance, use independently reviewed, time-separated labels, representative segments and agreed alert budgets. Compare rules and model performance and investigate false positives and missed cases. Dataset-fitted models use the same population for fitting and scoring, so their evaluation is exploratory. No automatic drift monitoring, calibrated probability or automatic retraining is provided.

## Deployment

Schema version 3 adds tenant-scoped mapping and evaluation tables. Run the migration with the migration role before deploying the API and workers. Local Compose runs the migration service automatically. Back up the database and follow the [operations guide](operations.md) for production upgrades.
