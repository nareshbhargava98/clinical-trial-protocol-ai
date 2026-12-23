import json

import pytest

from ctprotocol import synthetic
from ctprotocol.tabular import read_csv
from ctprotocol.validator import DatasetValidator, parse_iso_date

SPEC = synthetic.DATA_DIR / "ae_spec_illustrative.json"


@pytest.fixture(scope="module")
def validator():
    return DatasetValidator.from_json(SPEC)


@pytest.fixture(scope="module")
def subjects():
    return read_csv(synthetic.DATA_DIR / "synthetic_subjects.csv")


def test_clean_dataset_has_no_findings(validator, subjects):
    rep = validator.validate(read_csv(synthetic.DATA_DIR / "synthetic_ae_clean.csv"), subjects)
    assert rep.findings == []
    assert rep.passed


def test_every_injected_corruption_is_caught_with_expected_rule(validator, subjects):
    rep = validator.validate(read_csv(synthetic.DATA_DIR / "synthetic_ae_corrupted.csv"), subjects)
    found = {(f.record, f.rule_id) for f in rep.findings}
    expected = {(3, "CT"), (5, "DATE-01"), (8, "REQ"), (10, "RANGE"), (12, "KEY-01"), (14, "TYPE"),
                (16, "COND-02"), (18, "CONS-01"), (20, "REF-01"), (22, "COND-01")}
    assert found == expected  # all caught, no false positives
    assert len(expected) == len(synthetic.CORRUPTIONS)
    assert rep.counts == {"ERROR": 8, "WARNING": 2, "NOTE": 0}
    assert not rep.passed


def test_in_memory_corruptions_and_dataset_level_checks(validator):
    rows = [
        {"STUDYID": "S", "USUBJID": "S-1", "AESEQ": "1", "AETERM": "Rash", "AESEV": "MILD", "AESER": "N",
         "AEOUT": "RECOVERING", "AESTDTC": "2025-02", "AEENDTC": "", "AETOXGR": "1.5", "EXTRA": "x"},
        {"STUDYID": "S", "USUBJID": "S-1", "AESEQ": "2", "AETERM": "Cough", "AESEV": "MILD", "AESER": "N",
         "AEOUT": "RECOVERED", "AESTDTC": "2025-02-30", "AEENDTC": "2025-01-01", "AETOXGR": "1", "EXTRA": "y"},
    ]
    rep = validator.validate(rows)
    found = {(f.record, f.rule_id) for f in rep.findings}
    assert (1, "TYPE") in found  # 1.5 is not an integer
    assert (2, "TYPE") in found  # 30 February is not a valid date
    assert (None, "EXTRA") in found  # undeclared variable noted
    assert not any(f.rule_id == "DATE-01" for f in rep.findings)  # invalid date not ordered
    assert not any(f.rule_id == "REF-01" for f in rep.findings)  # no reference supplied


def test_missing_required_column_is_dataset_level_error(validator):
    rows = [{"STUDYID": "S", "USUBJID": "S-1", "AESEQ": "1"}]
    rep = validator.validate(rows)
    missing = {f.variable for f in rep.findings if f.rule_id == "COL"}
    assert missing == {"AETERM", "AESEV", "AESER", "AEOUT", "AESTDTC"}


def test_report_json_roundtrip(validator, subjects):
    rep = validator.validate(read_csv(synthetic.DATA_DIR / "synthetic_ae_corrupted.csv"), subjects)
    d = json.loads(json.dumps(rep.to_dict()))
    assert d["passed"] is False and len(d["findings"]) == 10


def test_iso_date_parser():
    assert parse_iso_date("2025-03-01")[1] is not None
    assert parse_iso_date("2025-03") == (True, None)
    assert parse_iso_date("2025-13")[0] is False
    assert parse_iso_date("03/15/2025")[0] is False


def test_unknown_codelist_reference_rejected():
    with pytest.raises(ValueError):
        DatasetValidator({"variables": [{"name": "X", "codelist": "NOPE"}], "codelists": {}})


def test_spec_is_labelled_illustrative():
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    assert "NOT CDISC" in spec["notice"]
