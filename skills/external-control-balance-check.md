---
name: external-control-balance-check
description: Build a propensity-score matched external control arm and decide whether covariate balance is adequate before any outcome comparison is reported.
---

# External control balance check

## When to use
A single-arm study needs a comparison group drawn from an external (here: synthetic real-world-style) pool.

## Inputs
- CSV with a `treated` 0/1 column, numeric covariates and an `outcome` column (see `synthetic_external_control.csv`).
- Pre-specified covariate list (default `PSM_COVARIATES` in `cli.py`). Choose covariates *before* looking at outcomes.

## Steps
1. Run design-stage balance only - inspect the SMD table before reading the effect lines: `ctprotocol match --data ext.csv --caliper 0.2`.
2. Check: model converged; >= 90 % of treated matched; every |SMD| after matching < 0.1; variance ratios within 0.5-2.
3. If balance fails, try in order: tighter caliper (0.1), 1:2 matching (`--ratio 2`), adding a squared term for the worst covariate to the CSV. Re-check after each single change.
4. Only once balance passes, report the matched ATT with its CI and the naive difference for contrast.
5. Record how many treated units were dropped; the estimand now applies to the matched subset only.

## Output
Balance table (before/after SMD and VR), match rate, ATT +/- CI, and a sentence on residual confounding by unmeasured variables.

## Guardrails
Matching balances only measured covariates. Never present the ATT as evidence of efficacy for regulatory or clinical purposes.
