# Clinical research: How many met the criteria?

Compare the recorded eligibility count with the full screening file.

**Source:** README.md · Demo output, src/ctprotocol/data/synthetic_population.csv in `clinical-trial-protocol-ai`. The download includes the aggregate snapshot,
not the underlying dataset. These are synthetic project examples or software checks.

| Measure | Value |
| --- | ---: |
| Screening records | 5,000 |
| Eligible records | 1,781 |

**Calculation:** 1,781 ÷ 5,000 × 100 = 35.62%

The remaining records did not pass every check. A reviewer still needs to distinguish exclusions from missing information. **Limit:** Eligibility in a simulation is not a forecast of enrollment.

## Reproduce the calculation

From the extracted folder or repository root, use Python 3.11 or later. No dependencies or API keys are needed.

```console
python -m agents.report
python -m agents.report prompt
```

The first command calculates the [result](examples/report-result.json) from the
[source snapshot](examples/report-input.json). It does not rerun the underlying study.
The second prints the [model prompt](examples/report-prompt.txt) locally.

## Check a Claude or ChatGPT answer

Optionally paste only the supplied prompt into a new chat. Save the JSON reply without
Markdown fences as `reply.json`. Use `Get-Content -Raw reply.json | python -m agents.report check`
in PowerShell or `python -m agents.report check < reply.json` in a POSIX shell.
Try removing a source in a copy: the checker should reject it. No data is sent automatically.
Agreement checks arithmetic and provenance, not scientific validity.

[Review skill](skills/check-report/SKILL.md) · Research and education only. Human review required.
