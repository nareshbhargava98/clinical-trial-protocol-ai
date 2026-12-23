import numpy as np
import pytest

from ctprotocol import psm, synthetic
from ctprotocol.cli import PSM_COVARIATES
from ctprotocol.tabular import numeric_matrix, read_csv


def test_logistic_newton_recovers_known_coefficients():
    rng = np.random.default_rng(0)
    n = 20000
    X = rng.normal(size=(n, 2))
    true = np.array([-0.5, 1.2, -0.8])  # intercept, b1, b2 on unit-variance covariates
    p = 1 / (1 + np.exp(-(true[0] + X @ true[1:])))
    y = (rng.random(n) < p).astype(float)
    model = psm.fit_logistic(X, y, l2=0.0)
    assert model.converged
    # convert back from standardised scale
    b = model.coef[1:] / model.scale
    b0 = model.coef[0] - np.sum(model.coef[1:] * model.mean / model.scale)
    assert b0 == pytest.approx(true[0], abs=0.06)
    assert b == pytest.approx(true[1:], abs=0.06)


def test_logistic_matches_closed_form_for_single_binary_covariate():
    # With one binary covariate the MLE probabilities equal the group proportions.
    x = np.array([0] * 40 + [1] * 60, dtype=float)[:, None]
    y = np.array([1] * 10 + [0] * 30 + [1] * 45 + [0] * 15, dtype=float)
    m = psm.fit_logistic(x, y, l2=0.0)
    probs = m.predict_proba(np.array([[0.0], [1.0]]))
    assert probs == pytest.approx([0.25, 0.75], abs=1e-8)


def test_smd_formula_hand_example():
    X = np.array([[1.0], [3.0], [2.0], [4.0]])
    t = np.array([0, 0, 1, 1], bool)
    # means 2 vs 3, variances (ddof=1) 2 and 2 -> SMD 1/sqrt(2)
    assert psm.standardized_differences(X, t)[0] == pytest.approx(1 / np.sqrt(2))


@pytest.fixture(scope="module")
def external():
    rows = read_csv(synthetic.DATA_DIR / "synthetic_external_control.csv")
    X = numeric_matrix(rows, PSM_COVARIATES)
    t = numeric_matrix(rows, ["treated"])[:, 0].astype(bool)
    y = numeric_matrix(rows, ["outcome"])[:, 0]
    return X, t, y


def test_matching_reduces_standardised_mean_differences(external):
    X, t, _ = external
    res = psm.match(X, t, PSM_COVARIATES, seed=7)
    assert np.max(np.abs(res.smd_before)) > 0.5
    assert np.max(np.abs(res.smd_after)) < 0.1
    assert np.all(np.abs(res.smd_after) < np.abs(res.smd_before) + 1e-9)
    assert res.n_matched_treated >= 0.9 * res.n_treated


def test_matching_without_replacement_and_within_caliper(external):
    X, t, _ = external
    res = psm.match(X, t, PSM_COVARIATES, ratio=2, seed=3)
    mt, mc = res.matched_indices
    assert len(set(mc.tolist())) == len(mc)  # no control reused
    assert not t[mc].any() and t[mt].all()
    lp = res.model.linear_predictor(X)
    for i, js in res.pairs:
        assert np.all(np.abs(lp[js] - lp[i]) <= res.caliper + 1e-12)


def test_matched_att_removes_confounding_bias(external):
    X, t, y = external
    res = psm.match(X, t, PSM_COVARIATES, seed=7)
    naive = psm.naive_difference(y, t)
    att = psm.att_from_matches(y, res)
    true = synthetic.TRUE_TREATMENT_EFFECT
    assert abs(naive - true) > 3.0  # naive comparison is badly confounded
    assert abs(att.estimate - true) < 1.0
    assert att.ci_low < true < att.ci_high


def test_tight_caliper_drops_treated_units(external):
    X, t, _ = external
    loose = psm.match(X, t, PSM_COVARIATES, caliper_sd=None, seed=1)
    tight = psm.match(X, t, PSM_COVARIATES, caliper_sd=0.001, seed=1)
    assert loose.n_matched_treated == loose.n_treated
    assert tight.n_matched_treated < loose.n_matched_treated
