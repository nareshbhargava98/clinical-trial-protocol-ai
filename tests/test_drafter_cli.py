import math

import pytest

from ctprotocol import drafter, synthetic
from ctprotocol.cli import main


def test_sample_size_means_textbook_value():
    # delta = 0.5 SD, alpha 0.05 two-sided, 80% power -> 2*(1.95996+0.84162)^2/0.25 = 62.79 -> 63
    assert drafter.sample_size_means(5, 10) == 63
    assert drafter.sample_size_means(10, 10) == 16


def test_sample_size_proportions_hand_value():
    za, zb = 1.959963984540054, 0.8416212335729143
    p1, p2 = 0.3, 0.5
    pbar = 0.4
    expected = math.ceil((za * math.sqrt(2 * pbar * (1 - pbar)) + zb * math.sqrt(p1 * 0.7 + p2 * 0.5)) ** 2 / 0.04)
    assert drafter.sample_size_proportions(p1, p2) == expected == 93


def test_dropout_inflation_and_draft_sections():
    outline = drafter.load_outline(synthetic.DATA_DIR / "protocol_outline_example.json")
    ss = drafter.compute_sample_size(outline["statistics"])
    assert ss.n_per_arm == math.ceil(ss.n_per_arm_evaluable / 0.85)
    text = drafter.draft_protocol(outline, "feasibility text")
    for heading in ("## 1. Protocol Synopsis", "## 2. Objectives and Endpoints", "## 3. Statistical Considerations"):
        assert heading in text
    assert f"{ss.total} participants" in text and "feasibility text" in text
    assert "$" not in text  # every placeholder filled


def test_invalid_design_rejected():
    with pytest.raises(ValueError):
        drafter.compute_sample_size({"endpoint_type": "survival"})


def test_synthetic_generation_is_deterministic():
    assert synthetic.generate_population(50) == synthetic.generate_population(50)
    assert synthetic.generate_population(50, seed=1) != synthetic.generate_population(50, seed=2)


def test_cli_demo_runs(capsys):
    assert main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "ELIGIBILITY RISK REPORT" in out and "Matched ATT" in out and "Status: FAIL" in out
