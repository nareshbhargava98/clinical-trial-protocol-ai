"""Synthetic (external) control arm construction by propensity-score matching.

Methods
-------
* Propensity score (Rosenbaum & Rubin, 1983) estimated with logistic
  regression fitted by Newton-Raphson / iteratively reweighted least squares
  in numpy, with an optional small L2 penalty for numerical stability.
* Greedy 1:k nearest-neighbour matching without replacement on the logit of
  the propensity score, with a caliper of 0.2 x pooled SD of the logit
  (Austin, 2011, Pharmaceutical Statistics).
* Balance diagnostics: standardised mean differences and variance ratios
  before and after matching (Stuart, 2010, Statistical Science; Austin, 2009).
  The SMD denominator is the *pre-matching* pooled SD so that before/after
  values are on the same scale.
* Average treatment effect on the treated (ATT) as the matched mean
  difference, with a paired-difference standard error.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Sequence

import numpy as np


@dataclass
class LogisticModel:
    """Fitted logistic regression on standardised covariates."""

    coef: np.ndarray  # includes intercept at position 0 (standardised scale)
    mean: np.ndarray
    scale: np.ndarray
    n_iter: int
    converged: bool
    feature_names: list[str] = field(default_factory=list)

    def linear_predictor(self, X: np.ndarray) -> np.ndarray:
        Z = (np.asarray(X, float) - self.mean) / self.scale
        return self.coef[0] + Z @ self.coef[1:]

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        return _sigmoid(self.linear_predictor(X))


def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 0.5 * (1.0 + np.tanh(0.5 * z))  # numerically stable logistic


def fit_logistic(X: np.ndarray, y: np.ndarray, l2: float = 1e-4, max_iter: int = 100, tol: float = 1e-10,
                 feature_names: Sequence[str] | None = None) -> LogisticModel:
    """Fit ``P(y=1|X)`` by Newton-Raphson on the penalised log-likelihood.

    Covariates are standardised internally; the intercept is not penalised.
    """
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    if X.ndim != 2 or len(X) != len(y):
        raise ValueError("X must be 2-D with len(X) == len(y)")
    mean = X.mean(axis=0)
    scale = X.std(axis=0)
    scale[scale == 0] = 1.0
    Z = np.column_stack([np.ones(len(X)), (X - mean) / scale])
    beta = np.zeros(Z.shape[1])
    penalty = np.full(Z.shape[1], l2)
    penalty[0] = 0.0
    converged = False
    it = 0
    for it in range(1, max_iter + 1):
        p = _sigmoid(Z @ beta)
        w = p * (1 - p)
        grad = Z.T @ (y - p) - penalty * beta
        hess = (Z * w[:, None]).T @ Z + np.diag(penalty)
        step = np.linalg.solve(hess + 1e-12 * np.eye(len(beta)), grad)
        beta = beta + step
        if np.max(np.abs(step)) < tol:
            converged = True
            break
    return LogisticModel(beta, mean, scale, it, converged, list(feature_names or []))


def standardized_differences(X: np.ndarray, treated: np.ndarray, denom_sd: np.ndarray | None = None) -> np.ndarray:
    """Standardised mean difference per column: (mean_T - mean_C) / pooled SD."""
    X = np.asarray(X, float)
    t = np.asarray(treated, bool)
    m1, m0 = X[t].mean(axis=0), X[~t].mean(axis=0)
    if denom_sd is None:
        denom_sd = np.sqrt((X[t].var(axis=0, ddof=1) + X[~t].var(axis=0, ddof=1)) / 2)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(denom_sd > 0, (m1 - m0) / denom_sd, 0.0)


def variance_ratios(X: np.ndarray, treated: np.ndarray) -> np.ndarray:
    t = np.asarray(treated, bool)
    v1, v0 = X[t].var(axis=0, ddof=1), X[~t].var(axis=0, ddof=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(v0 > 0, v1 / v0, np.nan)


@dataclass
class MatchResult:
    """Outcome of matching plus balance diagnostics."""

    pairs: list[tuple[int, list[int]]]  # treated index -> matched control indices
    caliper: float
    n_treated: int
    n_matched_treated: int
    propensity: np.ndarray
    smd_before: np.ndarray
    smd_after: np.ndarray
    vr_before: np.ndarray
    vr_after: np.ndarray
    feature_names: list[str]
    model: LogisticModel

    @property
    def matched_indices(self) -> tuple[np.ndarray, np.ndarray]:
        """Indices of matched treated and matched control units (controls may be k per treated)."""
        t = np.array([i for i, _ in self.pairs], dtype=int)
        c = np.array([j for _, js in self.pairs for j in js], dtype=int)
        return t, c


def match(X: np.ndarray, treated: np.ndarray, feature_names: Sequence[str], ratio: int = 1,
          caliper_sd: float | None = 0.2, seed: int = 0) -> MatchResult:
    """Greedy nearest-neighbour matching on the logit propensity score.

    Treated units are processed in a seeded random order (avoids order bias
    from data layout). Each takes the ``ratio`` closest still-unused controls
    whose distance is within the caliper; treated units without any eligible
    control are dropped and reported.
    """
    X = np.asarray(X, float)
    t = np.asarray(treated).astype(bool)
    model = fit_logistic(X, t.astype(float), feature_names=feature_names)
    lp = model.linear_predictor(X)
    ps = _sigmoid(lp)
    pooled_lp_sd = math.sqrt((lp[t].var(ddof=1) + lp[~t].var(ddof=1)) / 2)
    caliper = math.inf if caliper_sd is None else caliper_sd * pooled_lp_sd

    t_idx = np.flatnonzero(t)
    c_idx = np.flatnonzero(~t)
    available = np.ones(len(c_idx), dtype=bool)
    rng = np.random.default_rng(seed)
    pairs: list[tuple[int, list[int]]] = []
    for i in rng.permutation(t_idx):
        dist = np.abs(lp[c_idx] - lp[i])
        dist[~available] = np.inf
        chosen: list[int] = []
        for _ in range(ratio):
            k = int(np.argmin(dist))
            if not np.isfinite(dist[k]) or dist[k] > caliper:
                break
            chosen.append(int(c_idx[k]))
            available[k] = False
            dist[k] = np.inf
        if chosen:
            pairs.append((int(i), chosen))

    pre_sd = np.sqrt((X[t].var(axis=0, ddof=1) + X[~t].var(axis=0, ddof=1)) / 2)
    smd_before = standardized_differences(X, t, pre_sd)
    vr_before = variance_ratios(X, t)
    mt = np.array([i for i, _ in pairs], dtype=int)
    mc = np.array([j for _, js in pairs for j in js], dtype=int)
    if len(mt) >= 2 and len(mc) >= 2:
        Xm = np.vstack([X[mt], X[mc]])
        tm = np.r_[np.ones(len(mt), bool), np.zeros(len(mc), bool)]
        smd_after = standardized_differences(Xm, tm, pre_sd)
        vr_after = variance_ratios(Xm, tm)
    else:
        smd_after = np.full(X.shape[1], np.nan)
        vr_after = np.full(X.shape[1], np.nan)
    return MatchResult(pairs, caliper, int(t.sum()), len(pairs), ps, smd_before, smd_after,
                       vr_before, vr_after, list(feature_names), model)


@dataclass
class EffectEstimate:
    estimate: float
    std_error: float
    ci_low: float
    ci_high: float
    n_pairs: int


def naive_difference(outcome: np.ndarray, treated: np.ndarray) -> float:
    t = np.asarray(treated).astype(bool)
    return float(outcome[t].mean() - outcome[~t].mean())


def att_from_matches(outcome: np.ndarray, result: MatchResult) -> EffectEstimate:
    """ATT = mean over matched treated of (y_t - mean of its matched controls)."""
    diffs = np.array([outcome[i] - outcome[js].mean() for i, js in result.pairs])
    if len(diffs) == 0:
        return EffectEstimate(float("nan"), float("nan"), float("nan"), float("nan"), 0)
    est = float(diffs.mean())
    se = float(diffs.std(ddof=1) / math.sqrt(len(diffs))) if len(diffs) > 1 else float("nan")
    return EffectEstimate(est, se, est - 1.96 * se, est + 1.96 * se, len(diffs))


def format_balance(result: MatchResult, naive: float | None = None, att: EffectEstimate | None = None,
                   true_effect: float | None = None) -> str:
    """Plain-text balance table and effect summary."""
    lines = [
        "SYNTHETIC CONTROL ARM - PROPENSITY SCORE MATCHING",
        "=" * 72,
        f"Logistic PS model: {result.model.n_iter} Newton iterations, converged={result.model.converged}",
        f"Caliper (0.2 x pooled SD of logit PS): {result.caliper:.4f}",
        f"Treated matched: {result.n_matched_treated}/{result.n_treated}"
        f" ({result.n_treated - result.n_matched_treated} dropped outside caliper)",
        "",
        f"  {'covariate':<14}{'SMD before':>12}{'SMD after':>12}{'VR before':>12}{'VR after':>11}",
    ]
    for k, name in enumerate(result.feature_names):
        lines.append(f"  {name:<14}{result.smd_before[k]:>12.3f}{result.smd_after[k]:>12.3f}"
                     f"{result.vr_before[k]:>12.2f}{result.vr_after[k]:>11.2f}")
    lines.append(f"  max |SMD|: before {np.nanmax(np.abs(result.smd_before)):.3f}"
                 f" -> after {np.nanmax(np.abs(result.smd_after)):.3f}  (common threshold 0.1)")
    if naive is not None and att is not None:
        lines += [
            "",
            f"Naive difference in means (trial - pool): {naive:+.2f}",
            f"Matched ATT estimate: {att.estimate:+.2f} (95% CI {att.ci_low:+.2f} to {att.ci_high:+.2f}, n={att.n_pairs})",
        ]
        if true_effect is not None:
            lines.append(f"Simulated true effect: {true_effect:+.2f}")
    return "\n".join(lines)
