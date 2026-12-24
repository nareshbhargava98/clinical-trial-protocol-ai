---
name: check-report
description: Reconcile the aggregate figures in the clinical research example and verify a proposed JSON summary.
---

# How many met the criteria?

1. Use `examples/report-input.json` only. The figures are a snapshot from README.md · Demo output, src/ctprotocol/data/synthetic_population.csv.
2. Compare the recorded eligibility count with the full screening file. Keep the units and source references together.
3. Run `python -m agents.report` and compare with `examples/report-result.json`.
4. To evaluate a model answer, pass its raw JSON to `python -m agents.report check` on standard input.
   Reject mismatched values, missing sources and changed review status.
5. Explain this limit: Eligibility in a simulation is not a forecast of enrollment. Leave approval to a human.
