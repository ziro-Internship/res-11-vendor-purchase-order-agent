from scripts.generate_data import build
from scripts.validate_data import load, validate


def test_data_is_valid():
    assert validate() == []


def test_committed_data_matches_generator():
    tables, expected = build()
    for name, rows in {**tables, "expected_exceptions": expected}.items():
        assert load(name) == rows, name
