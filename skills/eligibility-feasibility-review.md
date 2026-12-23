---
name: eligibility-feasibility-review
description: Quantify how a draft set of inclusion/exclusion criteria affects screen failure, enrolment time and representativeness, and propose evidence-based relaxations.
---

# Eligibility feasibility review

## When to use
A protocol team has draft eligibility criteria and wants to know which ones drive screen failure and how the eligible population differs from the source population.

## Inputs
- Criteria JSON following `src/ctprotocol/data/criteria_example.json`.
- Population CSV (default: the bundled synthetic population). Must be de-identified.
- Operational assumptions: target enrolment, number of sites, screened/site/month, consent rate, activation ramp.

## Steps
1. Validate the criteria file loads: `python -c "from ctprotocol.eligibility import CriteriaSet; CriteriaSet.from_json('criteria.json')"`.
2. Run the baseline: `ctprotocol screen --criteria criteria.json --population pop.csv --json baseline.json`.
3. Read the *most restrictive* list. For the top two criteria by **unique** removal, create a variant file relaxing only that criterion (e.g. widen an age bound or ECOG 0-2).
4. Re-run each variant and tabulate: eligible %, months to target, age SMD, race/ethnicity total variation distance.
5. Recommend changes only as *options for the team*, each with its numeric trade-off and a scientific-rationale question the clinicians must answer.

## Output
A table `variant | eligible % | screen-failure % | months to target | max |SMD| | TVD` and 3-5 bullets. End with the standard disclaimer (synthetic data; not for clinical or regulatory use).

## Guardrails
Never say a criterion is "safe to remove"; safety and scientific justification are clinical decisions outside this tool.
