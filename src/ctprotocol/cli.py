"""Command-line interface: ``ctprotocol <command>`` (or ``python main.py <command>``)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

import numpy as np

from . import __version__, drafter, eligibility, psm, synthetic, validator
from .tabular import numeric_matrix, read_csv

DATA = synthetic.DATA_DIR
DEFAULTS = {
    "population": DATA / "synthetic_population.csv",
    "criteria": DATA / "criteria_example.json",
    "external": DATA / "synthetic_external_control.csv",
    "spec": DATA / "ae_spec_illustrative.json",
    "ae": DATA / "synthetic_ae_corrupted.csv",
    "subjects": DATA / "synthetic_subjects.csv",
    "outline": DATA / "protocol_outline_example.json",
}
PSM_COVARIATES = ["age", "female", "ecog", "egfr", "bmi", "prior_lines", "diabetes"]
BANNER = ("NOTE: research/educational tool. Synthetic data only. "
          "Not validated for clinical or regulatory use.")


def cmd_generate(args: argparse.Namespace) -> int:
    paths = synthetic.generate_all(args.out)
    for name, p in vars(paths).items():
        print(f"wrote {name:<17} {p}")
    return 0


def cmd_screen(args: argparse.Namespace) -> int:
    spec = eligibility.CriteriaSet.from_json(args.criteria)
    rep = eligibility.analyze(read_csv(args.population), spec)
    print(eligibility.format_report(rep))
    if args.json:
        out = {
            "protocol": rep.protocol, "n_source": rep.n_source, "n_eligible": rep.n_eligible,
            "screen_failure_rate": rep.screen_failure_rate,
            "funnel": [{"id": s.criterion.id, "removed": s.removed, "remaining": s.remaining_after} for s in rep.funnel],
            "impacts": [{"id": i.criterion.id, "marginal": i.marginal_removed, "unique": i.unique_removed}
                        for i in rep.most_restrictive],
            "months_to_target": rep.projection.months_to_target,
            "total_variation": rep.representativeness.total_variation,
        }
        Path(args.json).write_text(json.dumps(out, indent=2), encoding="utf-8")
    return 0


def cmd_match(args: argparse.Namespace) -> int:
    rows = read_csv(args.data)
    X = numeric_matrix(rows, PSM_COVARIATES)
    t = numeric_matrix(rows, ["treated"])[:, 0].astype(bool)
    y = numeric_matrix(rows, ["outcome"])[:, 0]
    res = psm.match(X, t, PSM_COVARIATES, ratio=args.ratio, caliper_sd=args.caliper, seed=args.seed)
    true_eff = synthetic.TRUE_TREATMENT_EFFECT if Path(args.data) == DEFAULTS["external"] else None
    print(psm.format_balance(res, psm.naive_difference(y, t), psm.att_from_matches(y, res), true_eff))
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    v = validator.DatasetValidator.from_json(args.spec)
    ref = read_csv(args.reference) if args.reference else None
    rep = v.validate(read_csv(args.data), ref)
    print(validator.format_report(rep, limit=args.limit))
    if args.json:
        Path(args.json).write_text(json.dumps(rep.to_dict(), indent=2), encoding="utf-8")
    return 0 if rep.passed or not args.strict else 1


def cmd_draft(args: argparse.Namespace) -> int:
    outline = drafter.load_outline(args.outline)
    summary = None
    if args.criteria and args.population:
        rep = eligibility.analyze(read_csv(args.population), eligibility.CriteriaSet.from_json(args.criteria))
        top = rep.most_restrictive[0]
        summary = (f"Applying the draft eligibility criteria to a synthetic screening population of {rep.n_source} "
                   f"gives an estimated screen-failure rate of {100 * rep.screen_failure_rate:.1f}%. The most "
                   f"restrictive criterion is {top.criterion.id} ({top.criterion.description}). Projected time "
                   f"to full enrolment is {rep.projection.months_to_target:.1f} months under the stated site assumptions.")
    text = drafter.draft_protocol(outline, summary)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote draft to {args.out}")
    else:
        print(text)
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    ns = argparse.Namespace
    print(BANNER, "\n")
    cmd_screen(ns(criteria=DEFAULTS["criteria"], population=DEFAULTS["population"], json=None))
    print()
    cmd_match(ns(data=DEFAULTS["external"], ratio=1, caliper=0.2, seed=7))
    print()
    cmd_validate(ns(spec=DEFAULTS["spec"], data=DEFAULTS["ae"], reference=DEFAULTS["subjects"],
                    json=None, limit=15, strict=False))
    print()
    outline = drafter.load_outline(DEFAULTS["outline"])
    ss = drafter.compute_sample_size(outline["statistics"])
    print("PROTOCOL DRAFT (excerpt) - run `ctprotocol draft` for the full text")
    print("=" * 72)
    print(f"Sample size: {ss.n_per_arm_evaluable} evaluable/arm -> {ss.n_per_arm}/arm after dropout, total {ss.total}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ctprotocol", description="Clinical protocol design and data-quality toolkit. " + BANNER)
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)

    g = sub.add_parser("generate-data", help="regenerate bundled synthetic datasets (seeded)")
    g.add_argument("--out", default=str(DATA))
    g.set_defaults(func=cmd_generate)

    s = sub.add_parser("screen", help="eligibility funnel and enrolment risk")
    s.add_argument("--criteria", default=str(DEFAULTS["criteria"]))
    s.add_argument("--population", default=str(DEFAULTS["population"]))
    s.add_argument("--json", help="optional JSON summary output path")
    s.set_defaults(func=cmd_screen)

    m = sub.add_parser("match", help="propensity-score matched synthetic control arm")
    m.add_argument("--data", default=str(DEFAULTS["external"]))
    m.add_argument("--ratio", type=int, default=1)
    m.add_argument("--caliper", type=float, default=0.2, help="caliper in SDs of the logit PS")
    m.add_argument("--seed", type=int, default=7)
    m.set_defaults(func=cmd_match)

    v = sub.add_parser("validate", help="validate a dataset against a JSON domain specification")
    v.add_argument("--data", default=str(DEFAULTS["ae"]))
    v.add_argument("--spec", default=str(DEFAULTS["spec"]))
    v.add_argument("--reference", default=str(DEFAULTS["subjects"]))
    v.add_argument("--json", help="optional JSON findings output path")
    v.add_argument("--limit", type=int, default=50)
    v.add_argument("--strict", action="store_true", help="exit 1 if any ERROR finding")
    v.set_defaults(func=cmd_validate)

    d = sub.add_parser("draft", help="draft protocol sections from an outline")
    d.add_argument("--outline", default=str(DEFAULTS["outline"]))
    d.add_argument("--criteria", default=str(DEFAULTS["criteria"]))
    d.add_argument("--population", default=str(DEFAULTS["population"]))
    d.add_argument("--out")
    d.set_defaults(func=cmd_draft)

    dm = sub.add_parser("demo", help="run every component on bundled synthetic data")
    dm.set_defaults(func=cmd_demo)
    return p


def main(argv: Sequence[str] | None = None) -> int:
    np.set_printoptions(precision=3, suppress=True)
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
