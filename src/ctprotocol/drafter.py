"""Template-driven drafting of protocol sections.

Sections are produced from :class:`string.Template` text written for this
repository and filled from a structured protocol outline (JSON). The
statistical-considerations section computes a sample size with the standard
normal-approximation formulae for comparing two means or two proportions
(see e.g. Chow, Shao & Wang, *Sample Size Calculations in Clinical Research*),
inflated for anticipated dropout.

The output is a *first draft for expert review*; it is not a protocol.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from string import Template
from typing import Any

from scipy import stats

SYNOPSIS = Template("""\
## 1. Protocol Synopsis

| Item | Description |
|---|---|
| Title | $title |
| Phase | $phase |
| Indication | $indication |
| Design | $design |
| Study population | $population |
| Investigational product | $intervention |
| Comparator | $comparator |
| Planned sample size | $total_n participants ($n_per_arm per arm, $arms arms) |
| Planned sites | $n_sites |
| Treatment duration | $duration |

**Rationale.** $rationale
""")

OBJECTIVES = Template("""\
## 2. Objectives and Endpoints

| Type | Objective | Endpoint |
|---|---|---|
$rows
""")

STATS = Template("""\
## 3. Statistical Considerations

### 3.1 Primary hypothesis
$hypothesis

### 3.2 Sample size
The primary endpoint is analysed as $endpoint_kind. Assuming $assumption, a two-sided
type I error of $alpha and power of $power_pct%, the normal-approximation formula gives
$n_raw evaluable participants per arm. Allowing for $dropout_pct% dropout, $n_per_arm
participants per arm ($total_n in total) will be enrolled.

### 3.3 Analysis populations
* Full analysis set: all randomised participants, analysed as randomised.
* Per-protocol set: participants without major protocol deviations.
* Safety set: all participants who receive at least one dose.

### 3.4 Primary analysis
$primary_analysis

### 3.5 Multiplicity and missing data
$multiplicity
$feasibility
""")


@dataclass(frozen=True)
class SampleSize:
    n_per_arm_evaluable: int
    n_per_arm: int
    total: int
    description: str
    endpoint_kind: str


def sample_size_means(delta: float, sd: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """n per arm = 2 (z_{1-a/2} + z_{1-b})^2 sd^2 / delta^2, rounded up."""
    if delta == 0 or sd <= 0:
        raise ValueError("delta must be non-zero and sd positive")
    za, zb = stats.norm.ppf(1 - alpha / 2), stats.norm.ppf(power)
    return math.ceil(2 * (za + zb) ** 2 * sd**2 / delta**2)


def sample_size_proportions(p1: float, p2: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Unpooled/pooled normal-approximation formula for two independent proportions."""
    if not (0 < p1 < 1 and 0 < p2 < 1) or p1 == p2:
        raise ValueError("need 0 < p1, p2 < 1 and p1 != p2")
    za, zb = stats.norm.ppf(1 - alpha / 2), stats.norm.ppf(power)
    pbar = (p1 + p2) / 2
    num = za * math.sqrt(2 * pbar * (1 - pbar)) + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))
    return math.ceil(num**2 / (p1 - p2) ** 2)


def compute_sample_size(design: dict[str, Any]) -> SampleSize:
    alpha = float(design.get("alpha", 0.05))
    power = float(design.get("power", 0.8))
    dropout = float(design.get("dropout", 0.1))
    arms = int(design.get("arms", 2))
    if design["endpoint_type"] == "continuous":
        n = sample_size_means(design["delta"], design["sd"], alpha, power)
        desc = f"a true difference in means of {design['delta']} with a common SD of {design['sd']}"
        kind = "a continuous outcome (difference in means)"
    elif design["endpoint_type"] == "binary":
        n = sample_size_proportions(design["p_control"], design["p_treatment"], alpha, power)
        desc = f"response proportions of {design['p_control']:.0%} (control) and {design['p_treatment']:.0%} (treatment)"
        kind = "a binary outcome (difference in proportions)"
    else:
        raise ValueError("endpoint_type must be 'continuous' or 'binary'")
    n_adj = math.ceil(n / (1 - dropout))
    return SampleSize(n, n_adj, n_adj * arms, desc, kind)


def draft_protocol(outline: dict[str, Any], eligibility_summary: str | None = None) -> str:
    """Fill all section templates from a protocol outline dictionary."""
    d = outline["statistics"]
    ss = compute_sample_size(d)
    arms = int(d.get("arms", 2))
    rows = []
    for obj in outline.get("objectives", []):
        rows.append(f"| {obj['type'].capitalize()} | {obj['objective']} | {obj['endpoint']} |")
    header = Template("# $title\n\n*Draft generated from a structured outline; requires review by qualified "
                      "clinical, statistical and regulatory experts. Not for clinical use.*\n").substitute(
        title=outline["title"])
    synopsis = SYNOPSIS.substitute(
        title=outline["title"], phase=outline["phase"], indication=outline["indication"],
        design=outline["design"], population=outline["population"], intervention=outline["intervention"],
        comparator=outline["comparator"], total_n=ss.total, n_per_arm=ss.n_per_arm, arms=arms,
        n_sites=outline.get("n_sites", "TBD"), duration=outline.get("duration", "TBD"),
        rationale=outline.get("rationale", "TBD"),
    )
    objectives = OBJECTIVES.substitute(rows="\n".join(rows))
    feasibility = ""
    if eligibility_summary:
        feasibility = f"\n### 3.6 Feasibility (eligibility simulation on synthetic data)\n{eligibility_summary}\n"
    statistics = STATS.substitute(
        hypothesis=d.get("hypothesis", "TBD"), endpoint_kind=ss.endpoint_kind, assumption=ss.description,
        alpha=d.get("alpha", 0.05), power_pct=round(100 * float(d.get("power", 0.8))),
        n_raw=ss.n_per_arm_evaluable, dropout_pct=round(100 * float(d.get("dropout", 0.1))),
        n_per_arm=ss.n_per_arm, total_n=ss.total,
        primary_analysis=d.get("primary_analysis", "TBD"),
        multiplicity=d.get("multiplicity", "TBD"), feasibility=feasibility,
    )
    return "\n".join([header, synopsis, objectives, statistics])


def load_outline(path: str | Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)
