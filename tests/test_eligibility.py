import math

import numpy as np
import pytest

from ctprotocol import eligibility, synthetic
from ctprotocol.eligibility import Criterion, CriteriaSet, EnrolmentAssumptions, analyze, project_enrolment
from ctprotocol.tabular import read_csv


def toy_rows():
    # 6 patients, hand-checkable
    return [
        {"age": "30", "ecog": "0", "smoker": "false", "sex": "F"},
        {"age": "80", "ecog": "0", "smoker": "false", "sex": "M"},
        {"age": "50", "ecog": "2", "smoker": "false", "sex": "M"},
        {"age": "45", "ecog": "1", "smoker": "true", "sex": "F"},
        {"age": "", "ecog": "1", "smoker": "false", "sex": "F"},
        {"age": "85", "ecog": "3", "smoker": "true", "sex": "M"},
    ]


def toy_spec():
    return CriteriaSet.from_dict({
        "protocol": "toy",
        "inclusion": [
            {"id": "I1", "field": "age", "operator": "between", "value": [18, 75]},
            {"id": "I2", "field": "ecog", "operator": "in", "value": [0, 1]},
        ],
        "exclusion": [{"id": "E1", "field": "smoker", "operator": "is_true"}],
        "enrolment": {"target_enrolment": 10, "n_sites": 2, "screened_per_site_per_month": 5,
                      "consent_rate": 1.0, "site_activation_months": 0},
        "representativeness": {"numeric": ["age"], "categorical": ["sex"]},
    })


def test_funnel_marginal_and_unique_counts_match_hand_calculation():
    rep = analyze(toy_rows(), toy_spec())
    # I1 fails: rows 2 (80), 5 (missing age -> cannot verify), 6 (85)
    # I2 fails: rows 3, 6 ; E1 removes rows 4, 6 ; only row 1 survives
    assert rep.n_eligible == 1
    assert rep.screen_failure_rate == pytest.approx(5 / 6)
    assert [s.removed for s in rep.funnel] == [3, 1, 1]
    assert [s.remaining_after for s in rep.funnel] == [3, 2, 1]
    impacts = {i.criterion.id: i for i in rep.impacts}
    assert impacts["I1"].marginal_removed == 3 and impacts["I1"].unique_removed == 2
    assert impacts["I2"].marginal_removed == 2 and impacts["I2"].unique_removed == 1
    assert impacts["E1"].marginal_removed == 2 and impacts["E1"].unique_removed == 1
    assert rep.most_restrictive[0].criterion.id == "I1"


def test_missing_value_semantics_inclusion_fails_exclusion_does_not():
    inc = Criterion("I", "inclusion", "x", ">=", 1)
    exc = Criterion("E", "exclusion", "x", ">=", 1)
    assert inc.passes({"x": ""}) is False
    assert exc.passes({"x": ""}) is True


def test_invalid_operator_and_duplicate_ids_rejected():
    with pytest.raises(ValueError):
        Criterion("X", "inclusion", "age", "approx", 3)
    with pytest.raises(ValueError):
        CriteriaSet.from_dict({"inclusion": [{"id": "A", "field": "a", "operator": ">", "value": 1}],
                               "exclusion": [{"id": "A", "field": "b", "operator": ">", "value": 1}]})


def test_enrolment_projection_closed_form_without_ramp():
    # 2 sites x 5 screened x consent 1.0 x eligibility 0.5 = 5/month -> 10 patients in exactly 2 months
    p = project_enrolment(0.5, EnrolmentAssumptions(10, 2, 5, 1.0, 0))
    assert p.enrolled_per_month_at_full_activation == pytest.approx(5.0)
    assert p.months_to_target == pytest.approx(2.0)
    assert p.screens_required == pytest.approx(20.0)


def test_enrolment_projection_with_linear_ramp():
    # ramp 4 months, full rate 10/month: cumulative 2.5, 7.5, 15 -> target 12 hit in month 3 at 0.6
    p = project_enrolment(1.0, EnrolmentAssumptions(12, 10, 1.0, 1.0, 4))
    assert p.monthly_cumulative[:2] == pytest.approx([2.5, 7.5])
    assert p.months_to_target == pytest.approx(2 + (12 - 7.5) / 7.5)
    assert math.isinf(project_enrolment(0.0, EnrolmentAssumptions()).months_to_target)


def test_representativeness_shift_on_toy_data():
    rep = analyze(toy_rows(), toy_spec())
    sex = rep.representativeness.categorical["sex"]
    assert sex["F"][0] == pytest.approx(0.5) and sex["F"][1] == pytest.approx(1.0)
    assert rep.representativeness.total_variation["sex"] == pytest.approx(0.5)


def test_bundled_population_age_restriction_shifts_age_down():
    rows = read_csv(synthetic.DATA_DIR / "synthetic_population.csv")
    spec = CriteriaSet.from_json(synthetic.DATA_DIR / "criteria_example.json")
    rep = analyze(rows, spec)
    assert rep.n_source == 5000
    assert 0.3 < rep.screen_failure_rate < 0.9
    # eligible patients must satisfy every criterion
    elig = [r for r, m in zip(rows, rep.eligible_mask) if m]
    assert all(18 <= float(r["age"]) <= 75 and r["ecog"] in {"0", "1"} for r in elig)
    assert rep.representativeness.numeric["age"][2] < -0.1  # capped age lowers the mean
    assert np.isfinite(rep.projection.months_to_target)
    text = eligibility.format_report(rep)
    assert "Screening funnel" in text and "I2" in text
