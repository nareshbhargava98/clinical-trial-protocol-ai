# Clinical research | How many met the criteria?

Compare the recorded eligibility count with the full screening file.

[![Screening records: 5,000 · Eligible records: 1,781](media/review.gif)](media/showcase.mp4)

**1,781 ÷ 5,000 × 100 = 35.62%** · Screening records: 5,000 · Eligible records: 1,781

The remaining records did not pass every check. A reviewer still needs to distinguish exclusions from missing information. Eligibility in a simulation is not a forecast of enrollment.

[See the calculation](SHOWCASE.md) · [Source figures](examples/report-input.json) · [Result](examples/report-result.json) · [HD video](media/showcase.mp4) · [Still image](media/showcase-poster.png)

Run `python -m agents.report` locally or [check an answer from Claude or ChatGPT](SHOWCASE.md#check-a-claude-or-chatgpt-answer).
[Agents](AGENTS.md) · [Skill library](SKILLS.md) · [Report skill](skills/check-report/SKILL.md)

Synthetic project example or software check. The 3D artwork is illustrative. Research and education only.

## Original toolkit: clinical-trial-protocol-ai
<!-- review-end -->

![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Status](https://img.shields.io/badge/status-research%20prototype-orange)
![Data](https://img.shields.io/badge/data-100%25%20synthetic-lightgrey)

A small, dependency-light toolkit for **clinical protocol design** and **clinical-data quality**:

1. **Eligibility risk analyzer** - applies JSON inclusion/exclusion criteria to a synthetic screening population and reports the screening funnel, the most restrictive criteria, the screen-failure rate, a projected enrolment timeline and the demographic shift of the eligible population.
2. **Synthetic control arm builder** - propensity-score matching implemented from scratch in numpy (Newton-Raphson logistic regression, greedy nearest-neighbour caliper matching) with standardised-mean-difference balance diagnostics.
3. **Specification-driven dataset validator** - checks a tabular dataset against a JSON domain specification (required variables, controlled terminology, types, ranges, key uniqueness, cross-record and cross-dataset consistency, ISO 8601 date ordering) and emits a structured findings report with severities.
4. **Protocol section drafter** - fills hand-written `string.Template` sections (synopsis, objectives/endpoints, statistical considerations incl. sample size) from a structured outline.

Core code runs on **numpy + scipy + the Python standard library only** (no pandas, no scikit-learn).

> **Disclaimer.** Research and educational use only. This software is **not validated for clinical or regulatory use** and must not be used to make decisions about patient care, trial conduct or regulatory submissions. **All bundled data are synthetic**, produced by a seeded script in this repository; no real patient, EHR, claims, registry or sponsor data are included or represented. The validator specification is an illustrative example written for this repository and is **not** CDISC Controlled Terminology or a published CDISC conformance rule set.

## Why it matters in drug development

Overly restrictive eligibility criteria are a leading cause of slow accrual, protocol amendments and trial populations that do not resemble the patients who will eventually receive a medicine. Quantifying *which* criterion removes *whom* before first-patient-in lets a protocol team trade scientific rigour against feasibility and representativeness on evidence rather than intuition. When randomisation is infeasible (rare diseases, single-arm oncology studies), external or synthetic control arms built from real-world-style data require careful covariate balancing, and balance must be demonstrated, not assumed. Finally, downstream analyses are only as trustworthy as the datasets they read - machine-checkable specifications catch structural errors long before database lock.

## Architecture

```mermaid
flowchart LR
    subgraph Inputs
        C[criteria JSON]
        P[(synthetic population CSV)]
        E[(synthetic trial + external pool CSV)]
        S[domain spec JSON<br/>illustrative]
        D[(synthetic AE-style CSV<br/>+ subject reference)]
        O[protocol outline JSON]
    end
    G[synthetic.py<br/>seeded generators] --> P & E & D
    C & P --> EL[eligibility.py<br/>funnel / impacts / accrual / representativeness]
    E --> PS[psm.py<br/>logistic PS / caliper NN matching / SMD / ATT]
    S & D --> V[validator.py<br/>variable checks + rule engine]
    O --> DR[drafter.py<br/>string.Template sections + sample size]
    EL -- feasibility summary --> DR
    EL & PS & V & DR --> CLI[cli.py / main.py<br/>plain-text + JSON reports]
```

## Quickstart

```bash
cd clinical-trial-protocol-ai
pip install -e .            # installs the `ctprotocol` console script (numpy, scipy)
ctprotocol demo             # run every component on bundled synthetic data

# individual commands
ctprotocol generate-data                      # regenerate synthetic data (seeded)
ctprotocol screen --criteria my_criteria.json --population my_population.csv --json funnel.json
ctprotocol match --data my_external_control.csv --ratio 1 --caliper 0.2
ctprotocol validate --data my_ae.csv --spec my_spec.json --reference my_subjects.csv --json findings.json --strict
ctprotocol draft --outline my_outline.json --out draft.md

# without installing
python main.py demo
python -m pytest -q
```

## Data schemas

All files below live in `src/ctprotocol/data/` and are regenerated by `python scripts/generate_synthetic_data.py`.

| File | Columns | Notes |
|---|---|---|
| `synthetic_population.csv` | `patient_id, age, sex, race_ethnicity, bmi, egfr, alt, hba1c, ecog, prior_lines, diabetes, cardiac_history, pregnant, hepatitis_b` | 5,000 simulated screening candidates; booleans as `true/false` |
| `synthetic_external_control.csv` | `subject_id, source, treated, age, female, ecog, egfr, bmi, prior_lines, diabetes, outcome` | 200 single-arm "trial" + 2,000 "external pool" subjects; outcome confounded by age/ECOG/eGFR; simulated true effect = -6.0 |
| `synthetic_subjects.csv` | `STUDYID, USUBJID, SEX, RFSTDTC` | subject reference table for cross-dataset checks |
| `synthetic_ae_clean.csv` / `synthetic_ae_corrupted.csv` | `STUDYID, USUBJID, AESEQ, AETERM, AESEV, AESER, AEOUT, AESTDTC, AEENDTC, AETOXGR` | AE-style records; the corrupted copy has 10 documented injected errors (`synthetic.CORRUPTIONS`) |

**Criteria JSON** (`criteria_example.json`): `inclusion` / `exclusion` lists of `{id, field, operator, value, description}` where `operator` is one of `> >= < <= == != in not_in between is_true is_false`; plus `enrolment` (`target_enrolment, n_sites, screened_per_site_per_month, consent_rate, site_activation_months`) and `representativeness` (`numeric`, `categorical` field lists). Missing values fail inclusion criteria (cannot be verified) and do not trigger exclusion criteria.

**Domain spec JSON** (`ae_spec_illustrative.json`): `codelists`, `variables` (`name, type[text|integer|float|date], required, codelist, min, max, max_length`) and `rules` of type `unique_key`, `date_order`, `conditional_required`, `conditional_value`, `constant_within_group`, `reference`, each with an `id` and `severity` (`ERROR|WARNING|NOTE`).

**Findings output** (`--json`): `{domain, n_records, passed, counts{ERROR,WARNING,NOTE}, by_rule{}, findings[{rule_id, severity, record, variable, value, message}]}`; `record` is the 1-based data row or `null` for dataset-level findings.

**Protocol outline JSON** (`protocol_outline_example.json`): title, phase, indication, design, population, intervention, comparator, objectives[], and `statistics` (`endpoint_type` `continuous` with `delta, sd` or `binary` with `p_control, p_treatment`; `alpha, power, dropout, arms`, narrative fields).

## Demo output (captured from `python main.py demo`)

```text
ELIGIBILITY RISK REPORT - SYN-001 illustrative Phase II protocol (fictional)
========================================================================
Source population (synthetic): 5000
Eligible after all criteria:   1781 (35.6%)
Estimated screen-failure rate: 64.4%

Screening funnel (criteria applied in protocol order)
  id    criterion                                    removed  remaining
        (start)                                                    5000
  I1    Age 18-75 years                                  686       4314
  I2    ECOG performance status 0-1                     1110       3204
  I3    eGFR >= 60 mL/min/1.73m2                         337       2867
  I4    BMI 18.5-40 kg/m2                                103       2764
  I5    >= 1 prior line of therapy                       764       2000
  E1    Clinically significant cardiac history           152       1848
  E2    Pregnancy                                         16       1832
  E3    ALT > 3x ULN (ULN taken as 40 U/L)                 3       1829
  E4    Uncontrolled diabetes (HbA1c > 9%)                10       1819
  E5    Active hepatitis B                                38       1781

Most restrictive criteria (marginal = alone; unique = only this criterion)
  I2    marginal  1350 ( 27.0%)  unique   598  ECOG performance status 0-1
  I5    marginal  1346 ( 26.9%)  unique   684  >= 1 prior line of therapy
  I3    marginal   822 ( 16.4%)  unique   222  eGFR >= 60 mL/min/1.73m2

Enrolment projection (expected value, linear site-activation ramp)
  Enrolled/month at full activation: 22.8
  Patients to screen for target:     842
  Time to target enrolment:          13.0 months

Representativeness shift (eligible vs source)
  age              mean   61.12 ->   56.57   SMD -0.386
  egfr             mean   77.24 ->   83.54   SMD +0.392
  ...

SYNTHETIC CONTROL ARM - PROPENSITY SCORE MATCHING
========================================================================
Logistic PS model: 8 Newton iterations, converged=True
Caliper (0.2 x pooled SD of logit PS): 0.2520
Treated matched: 199/200 (1 dropped outside caliper)

  covariate       SMD before   SMD after   VR before   VR after
  age                 -0.875       0.041        0.58       0.69
  female               0.103      -0.010        1.02       1.00
  ecog                -0.808      -0.083        0.57       0.75
  egfr                 0.666      -0.069        1.02       1.15
  bmi                 -0.369      -0.036        0.96       0.97
  prior_lines         -0.471       0.035        0.69       1.02
  diabetes            -0.313       0.012        0.66       1.03
  max |SMD|: before 0.875 -> after 0.083  (common threshold 0.1)

Naive difference in means (trial - pool): -11.30
Matched ATT estimate: -6.08 (95% CI -6.89 to -5.28, n=199)
Simulated true effect: -6.00

DATASET VALIDATION REPORT - domain AE_ILLUSTRATIVE (illustrative specification)
========================================================================
Records: 123   ERROR: 8   WARNING: 2   NOTE: 0
Status: FAIL
  sev     rule       rec  variable       message
  ERROR   CT           3  AESEV          AESEV='VERY BAD' not in codelist SEVERITY_ILLUSTRATIVE
  ERROR   DATE-01      5  AEENDTC        AEENDTC (2025-06-05) is before AESTDTC (2025-06-15)
  ERROR   REQ          8  AETERM         AETERM is required but missing
  ERROR   KEY-01      12  USUBJID,AESEQ  duplicate key ('SYN-001-0008', '1') (first seen in record 11)
  ERROR   TYPE        14  AESTDTC        AESTDTC is not an ISO 8601 date (YYYY[-MM[-DD]])
  ERROR   COND-02     16  AESER          AESER must be in ['Y'] when AEOUT in ['FATAL']
  ERROR   CONS-01     18  STUDYID        STUDYID differs from the value 'SYN-001' used in other records of USUBJID=SYN-001-0012
  ERROR   REF-01      20  USUBJID        USUBJID='SYN-001-9999' not found in the reference dataset
  WARNING RANGE       10  AETOXGR        AETOXGR=9 outside [1, 5]
  WARNING COND-01     22  AEENDTC        AEENDTC is required when AEOUT in ['RECOVERED']

PROTOCOL DRAFT (excerpt) - run `ctprotocol draft` for the full text
========================================================================
Sample size: 91 evaluable/arm -> 108/arm after dropout, total 216
```

The matched estimate recovers the simulated effect (-6.0) while the naive comparison (-11.3) is badly confounded - this is only demonstrable because the data are simulated with a known truth. All ten deliberately injected corruptions are caught with no false positives, and the clean file passes with zero findings.

## Methods and references

Standard, openly published methods implemented from scratch; descriptions here are my own summaries.

| Component | Method | Reference |
|---|---|---|
| Eligibility funnel | Ordered attrition plus marginal/unique per-criterion attrition | Common feasibility practice; see e.g. Kim et al., "Broadening eligibility criteria to make clinical trials more representative", J Clin Oncol 2017 |
| Enrolment projection | Expected-value accrual with linear site-activation ramp | Barnard, Dent & Cook, "A systematic review of models to predict recruitment to multicentre clinical trials", BMC Med Res Methodol 2010 |
| Representativeness | Standardised mean difference; total variation distance | Cohen 1988; standard probability metric |
| Propensity score | Logistic regression by Newton-Raphson / IRLS | Rosenbaum & Rubin, Biometrika 1983; McCullagh & Nelder, *Generalized Linear Models* |
| Matching | Greedy nearest neighbour without replacement, caliper 0.2 SD of logit PS | Austin, Pharm Stat 2011 |
| Balance | SMD (threshold 0.1) and variance ratios | Austin, Stat Med 2009; Stuart, Stat Sci 2010 |
| Effect | ATT as matched mean difference | Imbens & Rubin, *Causal Inference*, 2015 |
| Validator | Metadata-driven checks inspired by the *principles* of CDISC SDTM/ADaM (variable metadata, codelists, keys, ISO 8601 dates) | ISO 8601; CDISC SDTM Implementation Guide concepts only - no CDISC content reproduced |
| Sample size | Normal-approximation formulae for two means / two proportions | Chow, Shao & Wang, *Sample Size Calculations in Clinical Research* |

## Repository layout

```text
clinical-trial-protocol-ai/
  AGENTS.md            agent operating guide
  skills/              reusable workflow templates
  main.py              python main.py demo
  scripts/generate_synthetic_data.py
  src/ctprotocol/      tabular, synthetic, eligibility, psm, validator, drafter, cli
  src/ctprotocol/data/ synthetic CSVs + illustrative JSON configs
  tests/               pytest suite (numerical assertions)
```

## Author

**Naresh Vallakati** - Computational Pharmacologist. MS in Pharmacology & Toxicology, Wright State University, Dayton, OH (2025-present); B.Pharm, JNTU Hyderabad. GitHub: [nareshbhargava98](https://github.com/nareshbhargava98) - nareshbhargava98@gmail.com

## License

MIT - see [LICENSE](LICENSE).


<!-- agent-showcase -->
## Synthetic agent showcase

See [SHOWCASE.md](SHOWCASE.md) for the source-linked report, animated walkthrough, and [SKILLS.md](SKILLS.md) index. The example is synthetic and not validated for clinical or regulatory use.
