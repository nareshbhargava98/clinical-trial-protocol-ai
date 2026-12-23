---
name: dataset-conformance-triage
description: Validate a tabular clinical-style dataset against a JSON domain specification, triage findings by severity and produce a data-query list.
---

# Dataset conformance triage

## When to use
A data manager wants a structured list of issues in an extract before analysis.

## Inputs
- Dataset CSV and a domain specification JSON (start from `ae_spec_illustrative.json`; it is illustrative, not CDISC content).
- Optional subject reference CSV for cross-dataset checks.

## Steps
1. Run: `ctprotocol validate --data ds.csv --spec spec.json --reference subjects.csv --json findings.json`.
2. Group findings: dataset-level (`COL`, `EXTRA`) first, then ERROR, then WARNING, then NOTE.
3. For each ERROR, draft one data query: record number, variable, observed value, expected rule, plain-language question to the site.
4. Identify systematic issues (same rule on > 5 % of records) and suggest a spec or extract fix rather than individual queries.
5. After corrections, re-run with `--strict` and confirm exit code 0.

## Output
`findings.json` path, a severity count table, a numbered query list and a short list of systematic issues.

## Guardrails
Do not modify source data automatically. Do not claim conformance to any official standard.
