---
name: protocol-section-drafting
description: Turn a structured study outline into first-draft synopsis, objectives/endpoints and statistical-considerations sections with a reproducible sample-size calculation.
---

# Protocol section drafting

## When to use
Early concept stage, when the team needs a consistent first draft to react to.

## Inputs
- Outline JSON following `protocol_outline_example.json` (endpoint type, effect size, SD or proportions, alpha, power, dropout).
- Optional criteria JSON + population CSV to include a feasibility paragraph.

## Steps
1. Confirm every statistical assumption has a stated source (prior study, pilot, literature); if not, mark it `TBD` and flag it.
2. Run `ctprotocol draft --outline outline.json --out draft.md`.
3. Cross-check the sample size by hand with the formula in `drafter.py` docstrings; report evaluable n, dropout-inflated n and total.
4. Run a sensitivity grid by editing `delta`/`sd` (or proportions) +/- 20 % and tabulate resulting n per arm.
5. Return the draft with a reviewer checklist: estimand definition, analysis model, multiplicity, missing-data strategy.

## Output
`draft.md`, a sensitivity table and the reviewer checklist.

## Guardrails
The draft is not a protocol. It requires review by qualified clinical, statistical and regulatory experts. Do not invent efficacy or safety claims for real products.
