# Skill index

The existing [AGENTS.md](AGENTS.md) defines the operating contract. These
playbooks are documentation for a human or compatible assistant; their
presence does not mean an autonomous runtime is running.

- [Dataset Conformance Triage](skills/dataset-conformance-triage.md)
- [Eligibility Feasibility Review](skills/eligibility-feasibility-review.md)
- [Evidence Handoff Review](skills/evidence-handoff-review.md)
- [External Control Balance Check](skills/external-control-balance-check.md)
- [Protocol Section Drafting](skills/protocol-section-drafting.md)

The evidence-handoff example is a deterministic, offline metadata check.
Bundled examples are synthetic and not validated for clinical or regulatory use.

<!-- review-case -->
## Clinical research example

[Which amendment was in effect?](skills/review-amendment-version/SKILL.md) · [Metadata exercise](examples/evidence_case.json) · [Expected JSON](examples/expected-handoff.json)

Ask the study coordinator for the amendment identifier and check it against the version history.

<!-- report-review -->
## Report review

[How many met the criteria?](SHOWCASE.md) · [Skill](skills/check-report/SKILL.md) · [Offline reviewer](agents/report.py)

Eligibility in a simulation is not a forecast of enrollment.
