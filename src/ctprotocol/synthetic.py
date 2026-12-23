"""Seeded generators for every dataset bundled with this repository.

ALL DATA PRODUCED HERE IS SYNTHETIC. No real patient, EHR, claims, registry
or sponsor data is used or represented. Distributions are hand-picked to look
plausible for a teaching example and are not calibrated to any real cohort.

Running :func:`generate_all` with the default seed reproduces the files under
``src/ctprotocol/data/`` byte-for-byte.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from .tabular import write_csv

DEFAULT_SEED = 20260101
DATA_DIR = Path(__file__).resolve().parent / "data"

RACE_LEVELS = ("White", "Black", "Asian", "Hispanic", "Other")
RACE_PROBS = (0.58, 0.14, 0.07, 0.17, 0.04)

POPULATION_FIELDS = [
    "patient_id", "age", "sex", "race_ethnicity", "bmi", "egfr", "alt",
    "hba1c", "ecog", "prior_lines", "diabetes", "cardiac_history",
    "pregnant", "hepatitis_b",
]


@dataclass(frozen=True)
class SyntheticPaths:
    """Locations of generated synthetic files."""

    population: Path
    external_control: Path
    ae_clean: Path
    ae_corrupted: Path
    subjects: Path


def _bool(x: bool | np.bool_) -> str:
    return "true" if bool(x) else "false"


def generate_population(n: int = 5000, seed: int = DEFAULT_SEED) -> list[dict[str, object]]:
    """Simulate a real-world-*style* (but entirely synthetic) screening population."""
    rng = np.random.default_rng(seed)
    age = np.clip(rng.normal(61, 13, n), 18, 95).round().astype(int)
    sex = np.where(rng.random(n) < 0.52, "F", "M")
    race = rng.choice(RACE_LEVELS, size=n, p=RACE_PROBS)
    bmi = np.clip(rng.lognormal(np.log(28), 0.18, n), 15, 60)
    egfr = np.clip(112 - 0.85 * (age - 20) + rng.normal(0, 14, n), 5, 140)
    alt = np.clip(rng.lognormal(np.log(25), 0.55, n), 5, 600)
    p_diab = 1 / (1 + np.exp(-(-5.0 + 0.12 * bmi + 0.02 * (age - 60))))
    diabetes = rng.random(n) < p_diab
    hba1c = np.clip(5.4 + 1.9 * diabetes + rng.normal(0, 0.6, n) + 0.9 * diabetes * rng.random(n), 4.0, 14.0)
    ecog = rng.choice([0, 1, 2, 3, 4], size=n, p=[0.36, 0.38, 0.16, 0.08, 0.02])
    ecog = np.where((age > 75) & (ecog < 2) & (rng.random(n) < 0.25), ecog + 1, ecog)
    prior_lines = np.minimum(rng.poisson(1.3, n), 6)
    p_card = 1 / (1 + np.exp(-(-4.2 + 0.045 * (age - 20))))
    cardiac = rng.random(n) < p_card
    pregnant = (sex == "F") & (age < 48) & (rng.random(n) < 0.06)
    hbv = rng.random(n) < 0.025

    rows: list[dict[str, object]] = []
    for i in range(n):
        rows.append({
            "patient_id": f"SYN{i + 1:05d}",
            "age": int(age[i]),
            "sex": str(sex[i]),
            "race_ethnicity": str(race[i]),
            "bmi": round(float(bmi[i]), 1),
            "egfr": round(float(egfr[i]), 1),
            "alt": round(float(alt[i]), 1),
            "hba1c": round(float(hba1c[i]), 1),
            "ecog": int(ecog[i]),
            "prior_lines": int(prior_lines[i]),
            "diabetes": _bool(diabetes[i]),
            "cardiac_history": _bool(cardiac[i]),
            "pregnant": _bool(pregnant[i]),
            "hepatitis_b": _bool(hbv[i]),
        })
    return rows


EXTERNAL_CONTROL_FIELDS = [
    "subject_id", "source", "treated", "age", "female", "ecog", "egfr",
    "bmi", "prior_lines", "diabetes", "outcome",
]

#: True simulated treatment effect on the continuous outcome (used by tests/demo).
TRUE_TREATMENT_EFFECT = -6.0


def generate_external_control(n_trial: int = 200, n_pool: int = 2000, seed: int = DEFAULT_SEED + 1) -> list[dict[str, object]]:
    """Simulate a single-arm trial plus a larger external (real-world-style) pool.

    The trial arm is younger and fitter than the pool, and the outcome depends
    on age, ECOG and eGFR, so a naive comparison is confounded. The true
    treatment effect is :data:`TRUE_TREATMENT_EFFECT`.
    """
    rng = np.random.default_rng(seed)

    def draw(n: int, trial: bool) -> dict[str, np.ndarray]:
        age = np.clip(rng.normal(57 if trial else 66, 9 if trial else 11, n), 18, 90)
        female = rng.random(n) < (0.50 if trial else 0.45)
        ecog = rng.choice([0, 1, 2], size=n, p=[0.55, 0.40, 0.05] if trial else [0.30, 0.45, 0.25])
        egfr = np.clip(105 - 0.7 * (age - 20) + rng.normal(6 if trial else 0, 13, n), 15, 140)
        bmi = np.clip(rng.normal(27.5 if trial else 29.5, 4.5, n), 16, 50)
        prior = np.minimum(rng.poisson(1.1 if trial else 1.6, n), 5)
        diab = rng.random(n) < (0.18 if trial else 0.30)
        return {"age": age, "female": female, "ecog": ecog, "egfr": egfr, "bmi": bmi, "prior": prior, "diab": diab}

    rows: list[dict[str, object]] = []
    for trial, n in ((True, n_trial), (False, n_pool)):
        d = draw(n, trial)
        noise = rng.normal(0, 4, n)
        outcome = (
            10.0 + 0.25 * (d["age"] - 60) + 3.0 * d["ecog"] - 0.08 * (d["egfr"] - 80)
            + 1.5 * d["diab"] + 0.6 * d["prior"] + noise
            + (TRUE_TREATMENT_EFFECT if trial else 0.0)
        )
        for i in range(n):
            idx = len(rows) + 1
            rows.append({
                "subject_id": f"{'TRT' if trial else 'EXT'}{idx:05d}",
                "source": "single_arm_trial" if trial else "external_pool",
                "treated": 1 if trial else 0,
                "age": round(float(d["age"][i]), 1),
                "female": int(d["female"][i]),
                "ecog": int(d["ecog"][i]),
                "egfr": round(float(d["egfr"][i]), 1),
                "bmi": round(float(d["bmi"][i]), 1),
                "prior_lines": int(d["prior"][i]),
                "diabetes": int(d["diab"][i]),
                "outcome": round(float(outcome[i]), 2),
            })
    return rows


AE_FIELDS = [
    "STUDYID", "USUBJID", "AESEQ", "AETERM", "AESEV", "AESER", "AEOUT",
    "AESTDTC", "AEENDTC", "AETOXGR",
]
AE_TERMS = ("Headache", "Nausea", "Fatigue", "Rash", "Diarrhoea", "Dizziness", "Cough", "Arthralgia")


def generate_subjects(n: int = 60, seed: int = DEFAULT_SEED + 2) -> list[dict[str, object]]:
    """Simulate a tiny subject-level reference table (demography-like)."""
    rng = np.random.default_rng(seed)
    start = date(2025, 3, 1)
    rows = []
    for i in range(n):
        rows.append({
            "STUDYID": "SYN-001",
            "USUBJID": f"SYN-001-{i + 1:04d}",
            "SEX": "F" if rng.random() < 0.5 else "M",
            "RFSTDTC": (start + timedelta(days=int(rng.integers(0, 120)))).isoformat(),
        })
    return rows


def generate_adverse_events(subjects: list[dict[str, object]], seed: int = DEFAULT_SEED + 3) -> list[dict[str, object]]:
    """Simulate a clean, internally consistent adverse-event style dataset."""
    rng = np.random.default_rng(seed)
    rows: list[dict[str, object]] = []
    for subj in subjects:
        first = date.fromisoformat(str(subj["RFSTDTC"]))
        for seq in range(1, int(rng.integers(0, 5)) + 1):
            sev_idx = int(rng.choice(3, p=[0.6, 0.3, 0.1]))
            severity = ("MILD", "MODERATE", "SEVERE")[sev_idx]
            grade = sev_idx + 1
            serious = "Y" if severity == "SEVERE" and rng.random() < 0.5 else "N"
            outcome = str(rng.choice(["RECOVERED", "RECOVERING", "NOT RECOVERED"], p=[0.75, 0.15, 0.10]))
            onset = first + timedelta(days=int(rng.integers(1, 150)))
            end = onset + timedelta(days=int(rng.integers(1, 30))) if outcome == "RECOVERED" else None
            rows.append({
                "STUDYID": subj["STUDYID"],
                "USUBJID": subj["USUBJID"],
                "AESEQ": seq,
                "AETERM": str(rng.choice(AE_TERMS)),
                "AESEV": severity,
                "AESER": serious,
                "AEOUT": outcome,
                "AESTDTC": onset.isoformat(),
                "AEENDTC": end.isoformat() if end else "",
                "AETOXGR": grade,
            })
    return rows


#: Documented list of corruptions injected by :func:`corrupt_adverse_events`.
CORRUPTIONS = (
    ("row 3", "AESEV set to an undefined code 'VERY BAD'"),
    ("row 5", "AEENDTC set 10 days before AESTDTC"),
    ("row 8", "AETERM blanked (required variable missing)"),
    ("row 10", "AETOXGR set to 9 (outside range 1-5)"),
    ("row 12", "AESEQ duplicated from previous record of same subject"),
    ("row 14", "AESTDTC set to non-ISO date '03/15/2025'"),
    ("row 16", "AEOUT set to FATAL while AESER remains N"),
    ("row 18", "STUDYID changed for one record of a subject"),
    ("row 20", "USUBJID changed to a subject not in the reference table"),
    ("row 22", "AEOUT RECOVERED with AEENDTC removed"),
)


def corrupt_adverse_events(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    """Return a copy of ``rows`` with the deliberate errors in :data:`CORRUPTIONS`.

    Row numbers are 1-based record positions. Rows are chosen so that the
    injected errors are independent of each other.
    """
    bad = [dict(r) for r in rows]
    bad[2]["AESEV"] = "VERY BAD"
    start = date.fromisoformat(str(bad[4]["AESTDTC"]))
    bad[4]["AEENDTC"] = (start - timedelta(days=10)).isoformat()
    bad[4]["AEOUT"] = "RECOVERED"
    bad[7]["AETERM"] = ""
    bad[9]["AETOXGR"] = 9
    # make row 12 duplicate the key of row 11 (force same subject)
    bad[11]["USUBJID"] = bad[10]["USUBJID"]
    bad[11]["STUDYID"] = bad[10]["STUDYID"]
    bad[11]["AESEQ"] = bad[10]["AESEQ"]
    bad[13]["AESTDTC"] = "03/15/2025"
    bad[13]["AEENDTC"] = ""
    bad[13]["AEOUT"] = "RECOVERING"
    bad[15]["AEOUT"] = "FATAL"
    bad[15]["AESER"] = "N"
    bad[15]["AEENDTC"] = ""
    bad[17]["STUDYID"] = "SYN-999"
    bad[19]["USUBJID"] = "SYN-001-9999"
    bad[21]["AEOUT"] = "RECOVERED"
    bad[21]["AEENDTC"] = ""
    return bad


def generate_all(out_dir: str | Path = DATA_DIR) -> SyntheticPaths:
    """Regenerate every bundled synthetic dataset into ``out_dir``."""
    out = Path(out_dir)
    paths = SyntheticPaths(
        population=out / "synthetic_population.csv",
        external_control=out / "synthetic_external_control.csv",
        ae_clean=out / "synthetic_ae_clean.csv",
        ae_corrupted=out / "synthetic_ae_corrupted.csv",
        subjects=out / "synthetic_subjects.csv",
    )
    write_csv(paths.population, generate_population(), POPULATION_FIELDS)
    write_csv(paths.external_control, generate_external_control(), EXTERNAL_CONTROL_FIELDS)
    subjects = generate_subjects()
    write_csv(paths.subjects, subjects, ["STUDYID", "USUBJID", "SEX", "RFSTDTC"])
    ae = generate_adverse_events(subjects)
    write_csv(paths.ae_clean, ae, AE_FIELDS)
    write_csv(paths.ae_corrupted, corrupt_adverse_events(ae), AE_FIELDS)
    return paths
