"""Protocol eligibility risk analysis.

Applies a structured inclusion/exclusion definition (JSON) to a screening
population and quantifies the screening funnel, criterion restrictiveness,
screen-failure rate, projected enrolment duration and the demographic shift of
the eligible population relative to the source population.

Methods
-------
* Sequential (ordered) funnel and per-criterion *marginal* and *unique*
  attrition - the same decomposition used in protocol feasibility work.
* Enrolment projection with a linear site-activation ramp: a deterministic
  expected-value accrual model (screened/site/month x consent rate x
  eligibility rate), in the spirit of the Poisson-accrual models reviewed by
  Barnard et al. (2010, BMC Med Res Methodol).
* Representativeness: per-category proportion differences, total variation
  distance between categorical distributions, and standardised mean
  differences (Cohen's d style, pooled SD) for numeric fields.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

import numpy as np

from .tabular import Row, is_missing, to_bool, to_float

OPERATORS = {">", ">=", "<", "<=", "==", "!=", "in", "not_in", "between", "is_true", "is_false"}


@dataclass(frozen=True)
class Criterion:
    """A single inclusion or exclusion rule.

    For an *inclusion* criterion a patient is kept when the condition holds.
    For an *exclusion* criterion a patient is removed when the condition holds.
    Missing data: an inclusion criterion cannot be verified and therefore
    fails; an exclusion criterion with missing data does not exclude.
    """

    id: str
    kind: str  # "inclusion" | "exclusion"
    field: str
    operator: str
    value: Any = None
    description: str = ""

    def __post_init__(self) -> None:
        if self.kind not in {"inclusion", "exclusion"}:
            raise ValueError(f"{self.id}: kind must be inclusion/exclusion, got {self.kind!r}")
        if self.operator not in OPERATORS:
            raise ValueError(f"{self.id}: unsupported operator {self.operator!r}")
        if self.operator == "between" and (not isinstance(self.value, list) or len(self.value) != 2):
            raise ValueError(f"{self.id}: 'between' needs a [low, high] list")

    def condition(self, row: Row) -> bool | None:
        """Evaluate the raw condition; ``None`` means the value is missing."""
        raw = row.get(self.field)
        if is_missing(raw):
            return None
        op, v = self.operator, self.value
        if op in {"is_true", "is_false"}:
            b = to_bool(raw)
            if b is None:
                return None
            return b if op == "is_true" else not b
        if op in {"in", "not_in"}:
            members = {str(x) for x in v}
            hit = str(raw) in members or _num_in(raw, v)
            return hit if op == "in" else not hit
        if op in {"==", "!="}:
            x = to_float(raw)
            equal = (x == float(v)) if isinstance(v, (int, float)) and not math.isnan(x) else str(raw) == str(v)
            return equal if op == "==" else not equal
        x = to_float(raw)
        if math.isnan(x):
            return None
        if op == "between":
            return float(v[0]) <= x <= float(v[1])
        return {">": x > v, ">=": x >= v, "<": x < v, "<=": x <= v}[op]

    def passes(self, row: Row) -> bool:
        """True when the patient survives this criterion."""
        cond = self.condition(row)
        if self.kind == "inclusion":
            return bool(cond)  # None (missing) -> fails
        return cond is not True


def _num_in(raw: str, values: Sequence[Any]) -> bool:
    x = to_float(raw)
    return not math.isnan(x) and any(isinstance(v, (int, float)) and x == float(v) for v in values)


@dataclass(frozen=True)
class EnrolmentAssumptions:
    """Operational assumptions for the enrolment projection."""

    target_enrolment: int = 300
    n_sites: int = 20
    screened_per_site_per_month: float = 4.0
    consent_rate: float = 0.8
    site_activation_months: float = 6.0


@dataclass
class CriteriaSet:
    """A parsed protocol eligibility definition."""

    name: str
    criteria: list[Criterion]
    enrolment: EnrolmentAssumptions = field(default_factory=EnrolmentAssumptions)
    numeric_fields: list[str] = field(default_factory=list)
    categorical_fields: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, spec: dict[str, Any]) -> "CriteriaSet":
        crits: list[Criterion] = []
        for kind in ("inclusion", "exclusion"):
            for c in spec.get(kind, []):
                crits.append(Criterion(id=c["id"], kind=kind, field=c["field"], operator=c["operator"],
                                       value=c.get("value"), description=c.get("description", "")))
        ids = [c.id for c in crits]
        if len(ids) != len(set(ids)):
            raise ValueError("criterion ids must be unique")
        rep = spec.get("representativeness", {})
        return cls(
            name=spec.get("protocol", "unnamed protocol"),
            criteria=crits,
            enrolment=EnrolmentAssumptions(**spec.get("enrolment", {})),
            numeric_fields=list(rep.get("numeric", [])),
            categorical_fields=list(rep.get("categorical", [])),
        )

    @classmethod
    def from_json(cls, path: str | Path) -> "CriteriaSet":
        with open(path, encoding="utf-8") as handle:
            return cls.from_dict(json.load(handle))


@dataclass
class FunnelStep:
    criterion: Criterion
    remaining_before: int
    removed: int
    remaining_after: int


@dataclass
class CriterionImpact:
    criterion: Criterion
    marginal_removed: int  # removed if this criterion were applied alone
    unique_removed: int  # removed by this criterion and by no other
    marginal_fraction: float


@dataclass
class EnrolmentProjection:
    eligibility_rate: float
    enrolled_per_month_at_full_activation: float
    months_to_target: float
    screens_required: float
    monthly_cumulative: list[float]


@dataclass
class RepresentativenessShift:
    categorical: dict[str, dict[str, tuple[float, float, float]]]  # field -> level -> (source, eligible, diff)
    total_variation: dict[str, float]
    numeric: dict[str, tuple[float, float, float]]  # field -> (source mean, eligible mean, SMD)


@dataclass
class EligibilityReport:
    protocol: str
    n_source: int
    n_eligible: int
    screen_failure_rate: float
    funnel: list[FunnelStep]
    impacts: list[CriterionImpact]
    projection: EnrolmentProjection
    representativeness: RepresentativenessShift
    eligible_mask: np.ndarray

    @property
    def most_restrictive(self) -> list[CriterionImpact]:
        return sorted(self.impacts, key=lambda c: (-c.marginal_removed, c.criterion.id))


def pass_matrix(rows: Sequence[Row], criteria: Sequence[Criterion]) -> np.ndarray:
    """Boolean ``(n_patients, n_criteria)`` matrix: patient survives criterion."""
    return np.array([[c.passes(r) for c in criteria] for r in rows], dtype=bool).reshape(len(rows), len(criteria))


def project_enrolment(eligibility_rate: float, a: EnrolmentAssumptions, max_months: int = 240) -> EnrolmentProjection:
    """Expected-value accrual with a linear site-activation ramp.

    Active sites at month ``m`` (1-based) are ``n_sites * min(1, m / ramp)``.
    Monthly enrolment = active sites x screened/site/month x consent x eligibility.
    The fractional month at which the target is crossed is linearly interpolated.
    """
    per_site = a.screened_per_site_per_month * a.consent_rate * eligibility_rate
    full_rate = a.n_sites * per_site
    cumulative: list[float] = []
    total = 0.0
    months = math.inf
    for m in range(1, max_months + 1):
        frac = 1.0 if a.site_activation_months <= 0 else min(1.0, m / a.site_activation_months)
        gained = a.n_sites * frac * per_site
        prev = total
        total += gained
        cumulative.append(total)
        if total >= a.target_enrolment and gained > 0:
            months = (m - 1) + (a.target_enrolment - prev) / gained
            break
    screens = a.target_enrolment / (a.consent_rate * eligibility_rate) if eligibility_rate > 0 else math.inf
    return EnrolmentProjection(eligibility_rate, full_rate, months, screens, cumulative)


def standardized_mean_difference(a: np.ndarray, b: np.ndarray) -> float:
    """SMD = (mean_b - mean_a) / sqrt((var_a + var_b) / 2)."""
    a, b = a[~np.isnan(a)], b[~np.isnan(b)]
    pooled = math.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2) if len(a) > 1 and len(b) > 1 else 0.0
    return 0.0 if pooled == 0 else float((b.mean() - a.mean()) / pooled)


def representativeness(rows: Sequence[Row], mask: np.ndarray, numeric: Sequence[str], categorical: Sequence[str]) -> RepresentativenessShift:
    """Compare eligible subset against the full source population."""
    cat: dict[str, dict[str, tuple[float, float, float]]] = {}
    tvd: dict[str, float] = {}
    for f in categorical:
        values = np.array([r.get(f, "") for r in rows])
        levels = sorted(set(values.tolist()))
        sub = values[mask]
        cat[f] = {}
        diffs = []
        for lvl in levels:
            p_src = float(np.mean(values == lvl))
            p_el = float(np.mean(sub == lvl)) if len(sub) else float("nan")
            cat[f][lvl] = (p_src, p_el, p_el - p_src)
            diffs.append(abs(p_el - p_src))
        tvd[f] = 0.5 * float(np.nansum(diffs))
    num: dict[str, tuple[float, float, float]] = {}
    for f in numeric:
        x = np.array([to_float(r.get(f)) for r in rows])
        num[f] = (float(np.nanmean(x)), float(np.nanmean(x[mask])) if mask.any() else float("nan"),
                  standardized_mean_difference(x, x[mask]) if mask.sum() > 1 else float("nan"))
    return RepresentativenessShift(cat, tvd, num)


def analyze(rows: Sequence[Row], spec: CriteriaSet) -> EligibilityReport:
    """Run the full eligibility risk analysis."""
    crits = spec.criteria
    pm = pass_matrix(rows, crits)
    n = len(rows)
    eligible = pm.all(axis=1) if crits else np.ones(n, dtype=bool)

    funnel: list[FunnelStep] = []
    alive = np.ones(n, dtype=bool)
    for j, c in enumerate(crits):
        before = int(alive.sum())
        alive = alive & pm[:, j]
        after = int(alive.sum())
        funnel.append(FunnelStep(c, before, before - after, after))

    impacts: list[CriterionImpact] = []
    for j, c in enumerate(crits):
        fails = ~pm[:, j]
        others = np.delete(pm, j, axis=1).all(axis=1) if pm.shape[1] > 1 else np.ones(n, dtype=bool)
        impacts.append(CriterionImpact(c, int(fails.sum()), int((fails & others).sum()), float(fails.mean()) if n else 0.0))

    rate = float(eligible.mean()) if n else 0.0
    return EligibilityReport(
        protocol=spec.name,
        n_source=n,
        n_eligible=int(eligible.sum()),
        screen_failure_rate=1.0 - rate,
        funnel=funnel,
        impacts=impacts,
        projection=project_enrolment(rate, spec.enrolment),
        representativeness=representativeness(rows, eligible, spec.numeric_fields, spec.categorical_fields),
        eligible_mask=eligible,
    )


def format_report(rep: EligibilityReport, top: int = 3) -> str:
    """Render a human-readable plain-text report."""
    lines = [
        f"ELIGIBILITY RISK REPORT - {rep.protocol}",
        "=" * 72,
        f"Source population (synthetic): {rep.n_source}",
        f"Eligible after all criteria:   {rep.n_eligible} ({100 * (1 - rep.screen_failure_rate):.1f}%)",
        f"Estimated screen-failure rate: {100 * rep.screen_failure_rate:.1f}%",
        "",
        "Screening funnel (criteria applied in protocol order)",
        f"  {'id':<6}{'criterion':<44}{'removed':>8}{'remaining':>11}",
        f"  {'':<6}{'(start)':<44}{'':>8}{rep.n_source:>11}",
    ]
    for s in rep.funnel:
        label = (s.criterion.description or f"{s.criterion.field} {s.criterion.operator} {s.criterion.value}")[:42]
        lines.append(f"  {s.criterion.id:<6}{label:<44}{s.removed:>8}{s.remaining_after:>11}")
    lines += ["", f"Most restrictive criteria (marginal = alone; unique = only this criterion)"]
    for imp in rep.most_restrictive[:top]:
        lines.append(f"  {imp.criterion.id:<6}marginal {imp.marginal_removed:>5} ({100 * imp.marginal_fraction:5.1f}%)"
                     f"  unique {imp.unique_removed:>5}  {imp.criterion.description}")
    p = rep.projection
    a_months = "not reached" if math.isinf(p.months_to_target) else f"{p.months_to_target:.1f} months"
    lines += [
        "",
        "Enrolment projection (expected value, linear site-activation ramp)",
        f"  Enrolled/month at full activation: {p.enrolled_per_month_at_full_activation:.1f}",
        f"  Patients to screen for target:     {p.screens_required:.0f}",
        f"  Time to target enrolment:          {a_months}",
        "",
        "Representativeness shift (eligible vs source)",
    ]
    r = rep.representativeness
    for f, (src, el, smd) in r.numeric.items():
        lines.append(f"  {f:<16} mean {src:7.2f} -> {el:7.2f}   SMD {smd:+.3f}")
    for f, levels in r.categorical.items():
        lines.append(f"  {f:<16} total variation distance {r.total_variation[f]:.3f}")
        for lvl, (src, el, d) in levels.items():
            lines.append(f"    {lvl:<14} {100 * src:5.1f}% -> {100 * el:5.1f}%  ({100 * d:+.1f} pp)")
    return "\n".join(lines)
