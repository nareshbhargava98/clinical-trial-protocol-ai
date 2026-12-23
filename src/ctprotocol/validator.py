"""Specification-driven clinical dataset validator.

The validator is *modelled on the principles* behind CDISC SDTM/ADaM
conformance checking (variable-level metadata, controlled terminology,
key uniqueness, cross-record and cross-dataset consistency, ISO 8601 dates)
but it ships **no official CDISC content**. The bundled specification
(``data/ae_spec_illustrative.json``) and its codelists were written by the
author of this repository purely for illustration; they are not the CDISC
Controlled Terminology, not a published conformance rule set and not
suitable for regulatory submission checks.

Specification format (JSON)::

    {
      "domain": "AE_ILLUSTRATIVE",
      "codelists": {"YN": ["Y", "N"], ...},
      "variables": [
        {"name": "AESEQ", "type": "integer", "required": true, "min": 1},
        {"name": "AESER", "type": "text", "required": true, "codelist": "YN"},
        {"name": "AESTDTC", "type": "date", "required": true}
      ],
      "rules": [
        {"id": "KEY-01", "type": "unique_key", "variables": ["USUBJID", "AESEQ"]},
        {"id": "DATE-01", "type": "date_order", "start": "AESTDTC", "end": "AEENDTC"},
        {"id": "COND-01", "type": "conditional_required",
         "if": {"variable": "AEOUT", "in": ["RECOVERED"]}, "then_required": "AEENDTC"},
        {"id": "COND-02", "type": "conditional_value",
         "if": {"variable": "AEOUT", "in": ["FATAL"]}, "then": {"variable": "AESER", "in": ["Y"]}},
        {"id": "CONS-01", "type": "constant_within_group", "group_by": "USUBJID", "variable": "STUDYID"},
        {"id": "REF-01", "type": "reference", "variable": "USUBJID", "reference_variable": "USUBJID"}
      ]
    }

Variable types: ``text``, ``integer``, ``float``, ``date`` (ISO 8601
``YYYY``, ``YYYY-MM`` or ``YYYY-MM-DD``; date ordering is evaluated only when
both dates are complete).
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Sequence

from .tabular import Row, is_missing

SEVERITIES = ("ERROR", "WARNING", "NOTE")
ISO_DATE = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$")
INT_RE = re.compile(r"^[+-]?\d+$")

DEFAULT_SEVERITY = {
    "COL": "ERROR",
    "REQ": "ERROR",
    "TYPE": "ERROR",
    "CT": "ERROR",
    "RANGE": "WARNING",
    "LEN": "WARNING",
    "EXTRA": "NOTE",
}


@dataclass(frozen=True)
class Finding:
    """One validation finding. ``record`` is the 1-based data row (None = dataset level)."""

    rule_id: str
    severity: str
    record: int | None
    variable: str | None
    value: str | None
    message: str


@dataclass
class ValidationReport:
    domain: str
    n_records: int
    findings: list[Finding] = field(default_factory=list)

    @property
    def counts(self) -> dict[str, int]:
        c = Counter(f.severity for f in self.findings)
        return {s: c.get(s, 0) for s in SEVERITIES}

    @property
    def by_rule(self) -> dict[str, int]:
        return dict(sorted(Counter(f.rule_id for f in self.findings).items()))

    @property
    def passed(self) -> bool:
        return self.counts["ERROR"] == 0

    @property
    def flagged_records(self) -> set[int]:
        return {f.record for f in self.findings if f.record is not None}

    def to_dict(self) -> dict[str, Any]:
        return {
            "domain": self.domain,
            "n_records": self.n_records,
            "passed": self.passed,
            "counts": self.counts,
            "by_rule": self.by_rule,
            "findings": [asdict(f) for f in self.findings],
        }


def parse_iso_date(value: str) -> tuple[bool, date | None]:
    """Return (is_valid_iso8601, full_date_or_None)."""
    m = ISO_DATE.match(value.strip())
    if not m:
        return False, None
    y, mo, d = m.groups()
    try:
        if d:
            return True, date(int(y), int(mo), int(d))
        if mo and not 1 <= int(mo) <= 12:
            return False, None
        return True, None
    except ValueError:
        return False, None


class DatasetValidator:
    """Validate a list of CSV rows against a JSON domain specification."""

    def __init__(self, spec: dict[str, Any]):
        self.spec = spec
        self.domain = spec.get("domain", "UNKNOWN")
        self.codelists: dict[str, list[str]] = spec.get("codelists", {})
        self.variables: list[dict[str, Any]] = spec.get("variables", [])
        self.rules: list[dict[str, Any]] = spec.get("rules", [])
        self.severity = {**DEFAULT_SEVERITY, **spec.get("severity_defaults", {})}
        for v in self.variables:
            cl = v.get("codelist")
            if cl and cl not in self.codelists:
                raise ValueError(f"variable {v['name']} references unknown codelist {cl}")

    @classmethod
    def from_json(cls, path: str | Path) -> "DatasetValidator":
        with open(path, encoding="utf-8") as handle:
            return cls(json.load(handle))

    def validate(self, rows: Sequence[Row], reference: Sequence[Row] | None = None) -> ValidationReport:
        report = ValidationReport(self.domain, len(rows))
        add = report.findings.append
        columns = set(rows[0].keys()) if rows else set()
        declared = {v["name"] for v in self.variables}

        for v in self.variables:
            if v["name"] not in columns:
                if v.get("required", False):
                    add(Finding("COL", self.severity["COL"], None, v["name"], None,
                                f"required variable {v['name']} is absent from the dataset"))
        for extra in sorted(columns - declared):
            add(Finding("EXTRA", self.severity["EXTRA"], None, extra, None,
                        f"variable {extra} is not declared in the specification"))

        for i, row in enumerate(rows, start=1):
            for v in self.variables:
                name = v["name"]
                if name not in row:
                    continue
                self._check_value(i, name, row[name], v, add)

        for rule in self.rules:
            handler = getattr(self, f"_rule_{rule['type']}", None)
            if handler is None:
                raise ValueError(f"unknown rule type {rule['type']!r}")
            handler(rule, rows, reference, add)

        report.findings.sort(key=lambda f: (SEVERITIES.index(f.severity), f.record or 0, f.rule_id))
        return report

    # -- variable-level checks ----------------------------------------------------
    def _check_value(self, i: int, name: str, raw: str, v: dict[str, Any], add) -> None:
        if is_missing(raw):
            if v.get("required", False):
                add(Finding("REQ", self.severity["REQ"], i, name, raw, f"{name} is required but missing"))
            return
        value = raw.strip()
        vtype = v.get("type", "text")
        number: float | None = None
        if vtype == "integer":
            if not INT_RE.match(value):
                add(Finding("TYPE", self.severity["TYPE"], i, name, raw, f"{name} must be an integer"))
                return
            number = float(value)
        elif vtype == "float":
            try:
                number = float(value)
            except ValueError:
                add(Finding("TYPE", self.severity["TYPE"], i, name, raw, f"{name} must be numeric"))
                return
        elif vtype == "date":
            ok, _ = parse_iso_date(value)
            if not ok:
                add(Finding("TYPE", self.severity["TYPE"], i, name, raw,
                            f"{name} is not an ISO 8601 date (YYYY[-MM[-DD]])"))
                return
        if number is not None:
            lo, hi = v.get("min"), v.get("max")
            if (lo is not None and number < lo) or (hi is not None and number > hi):
                add(Finding("RANGE", self.severity["RANGE"], i, name, raw, f"{name}={value} outside [{lo}, {hi}]"))
        cl = v.get("codelist")
        if cl and value not in self.codelists[cl]:
            add(Finding("CT", self.severity["CT"], i, name, raw, f"{name}='{value}' not in codelist {cl}"))
        max_len = v.get("max_length")
        if max_len is not None and len(value) > max_len:
            add(Finding("LEN", self.severity["LEN"], i, name, raw, f"{name} longer than {max_len} characters"))

    # -- record / dataset-level rules --------------------------------------------
    @staticmethod
    def _sev(rule: dict[str, Any], default: str = "ERROR") -> str:
        sev = rule.get("severity", default)
        if sev not in SEVERITIES:
            raise ValueError(f"rule {rule.get('id')}: bad severity {sev}")
        return sev

    def _rule_unique_key(self, rule, rows, reference, add) -> None:
        seen: dict[tuple[str, ...], int] = {}
        for i, row in enumerate(rows, start=1):
            key = tuple(row.get(k, "").strip() for k in rule["variables"])
            if key in seen:
                add(Finding(rule["id"], self._sev(rule), i, ",".join(rule["variables"]), "|".join(key),
                            f"duplicate key {key} (first seen in record {seen[key]})"))
            else:
                seen[key] = i

    def _rule_date_order(self, rule, rows, reference, add) -> None:
        s, e = rule["start"], rule["end"]
        for i, row in enumerate(rows, start=1):
            _, d0 = parse_iso_date(row.get(s, "") or "x")
            _, d1 = parse_iso_date(row.get(e, "") or "x")
            if d0 and d1 and d1 < d0:
                add(Finding(rule["id"], self._sev(rule), i, e, row.get(e),
                            f"{e} ({d1}) is before {s} ({d0})"))

    @staticmethod
    def _cond(cond: dict[str, Any], row: Row) -> bool:
        return row.get(cond["variable"], "").strip() in set(cond["in"])

    def _rule_conditional_required(self, rule, rows, reference, add) -> None:
        target = rule["then_required"]
        for i, row in enumerate(rows, start=1):
            if self._cond(rule["if"], row) and is_missing(row.get(target)):
                add(Finding(rule["id"], self._sev(rule), i, target, row.get(target),
                            f"{target} is required when {rule['if']['variable']} in {rule['if']['in']}"))

    def _rule_conditional_value(self, rule, rows, reference, add) -> None:
        then = rule["then"]
        for i, row in enumerate(rows, start=1):
            if self._cond(rule["if"], row) and not self._cond(then, row):
                add(Finding(rule["id"], self._sev(rule), i, then["variable"], row.get(then["variable"]),
                            f"{then['variable']} must be in {then['in']} when "
                            f"{rule['if']['variable']} in {rule['if']['in']}"))

    def _rule_constant_within_group(self, rule, rows, reference, add) -> None:
        g, var = rule["group_by"], rule["variable"]
        groups: dict[str, list[int]] = defaultdict(list)
        for i, row in enumerate(rows, start=1):
            groups[row.get(g, "")].append(i)
        for key, idx in groups.items():
            values = Counter(rows[i - 1].get(var, "") for i in idx)
            if len(values) > 1:
                modal = values.most_common(1)[0][0]
                for i in idx:
                    val = rows[i - 1].get(var, "")
                    if val != modal:
                        add(Finding(rule["id"], self._sev(rule), i, var, val,
                                    f"{var} differs from the value '{modal}' used in other records of {g}={key}"))

    def _rule_reference(self, rule, rows, reference, add) -> None:
        if reference is None:
            return
        allowed = {r.get(rule.get("reference_variable", rule["variable"]), "") for r in reference}
        var = rule["variable"]
        for i, row in enumerate(rows, start=1):
            if row.get(var, "") not in allowed:
                add(Finding(rule["id"], self._sev(rule), i, var, row.get(var),
                            f"{var}='{row.get(var)}' not found in the reference dataset"))


def format_report(rep: ValidationReport, limit: int = 25) -> str:
    c = rep.counts
    lines = [
        f"DATASET VALIDATION REPORT - domain {rep.domain} (illustrative specification)",
        "=" * 72,
        f"Records: {rep.n_records}   ERROR: {c['ERROR']}   WARNING: {c['WARNING']}   NOTE: {c['NOTE']}",
        f"Status: {'PASS' if rep.passed else 'FAIL'}",
        "Findings by rule: " + (", ".join(f"{k}={v}" for k, v in rep.by_rule.items()) or "none"),
    ]
    if rep.findings:
        lines += ["", f"  {'sev':<8}{'rule':<9}{'rec':>5}  {'variable':<15}message"]
        for f in rep.findings[:limit]:
            rec = "-" if f.record is None else str(f.record)
            lines.append(f"  {f.severity:<8}{f.rule_id:<9}{rec:>5}  {str(f.variable):<15}{f.message}")
        if len(rep.findings) > limit:
            lines.append(f"  ... {len(rep.findings) - limit} more")
    return "\n".join(lines)
