import json

import pandas as pd
import pytest

from olist_project.miners.cleverminer_tasks import mine_4ft
from olist_project.miners.common import category_label


@pytest.fixture
def mining_frame():
    return pd.DataFrame({
        "segment": ["A"] * 400 + ["B"] * 600,
        "low_rating": ["ano"] * 240 + ["ne"] * 160 + ["ano"] * 60 + ["ne"] * 540,
    })


def mine(frame, tmp_path, **options):
    parameters = {"attributes": ["segment"], "quantifiers": {"Base": 100, "conf": 0.25, "aad": 0.5},
                  "max_length": 1, "log_path": tmp_path / "ft.log"}
    parameters.update(options)
    return mine_4ft(frame, **parameters)


def test_real_cleverminer_matches_hand_calculated_table(mining_frame, tmp_path):
    before = mining_frame.copy(deep=True)
    result = mine(mining_frame, tmp_path)
    assert result["rule_count"] == result["verified_rule_count"] == 1
    rule = result["rules"][0]
    assert rule["condition"] == {"segment": "A"}
    assert rule["conclusion"] == {"low_rating": "ano"}
    assert rule["fourfold"] == [240, 160, 60, 540]
    assert rule["base"] == 240 and rule["segment_n"] == 400
    assert rule["population_n"] == 1000
    for name, expected in {"confidence": 0.6, "support": 0.24, "reference": 0.3, "lift": 2, "aad": 1}.items():
        assert rule[name] == pytest.approx(expected)
    assert rule["library_quantifiers"]["fourfold"] == rule["fourfold"]
    assert "Starting to mine rules" in (tmp_path / "ft.log").read_text()
    json.dumps(result, allow_nan=False)
    pd.testing.assert_frame_equal(mining_frame, before)


def test_real_numeric_categories_keep_original_text(mining_frame, tmp_path):
    mining_frame["segment"] = mining_frame.segment.map({"A": "1", "B": "2"})
    result = mine(mining_frame, tmp_path)
    assert result["rules"][0]["condition"] == {"segment": "1"}
    assert result["rules"][0]["fourfold"] == [240, 160, 60, 540]


def test_real_miner_can_return_no_rules(mining_frame, tmp_path):
    result = mine(mining_frame, tmp_path, quantifiers={"Base": 1001, "conf": 0.25, "aad": 0.5})
    assert result["rule_count"] == result["verified_rule_count"] == 0
    assert result["rules"] == []
    assert "Starting to mine rules" in (tmp_path / "ft.log").read_text()


def test_real_conjunctions_use_declared_singleton_categories(mining_frame, tmp_path):
    mining_frame["other"] = ["X", "Y"] * 500
    result = mine(mining_frame, tmp_path, attributes=["segment", "other"], max_length=2)
    conditions = [rule["condition"] for rule in result["rules"]]
    assert {"segment": "A", "other": "X"} in conditions
    assert {"segment": "A", "other": "Y"} in conditions
    for rule in result["rules"]:
        assert 1 <= len(rule["condition"]) <= 2
        assert set(rule["condition"]) <= {"segment", "other"}
        assert rule["conclusion"] == {"low_rating": "ano"}


@pytest.mark.parametrize("case", ["empty", "missing_column", "missing_category", "missing_positive", "target_in_antecedent"])
def test_invalid_input_cannot_be_reported_as_success(mining_frame, tmp_path, case):
    options = {}
    if case == "empty":
        mining_frame = mining_frame.iloc[:0]
    elif case == "missing_column":
        mining_frame = mining_frame.drop(columns="segment")
    elif case == "missing_category":
        mining_frame.loc[0, "segment"] = None
    elif case == "missing_positive":
        mining_frame["low_rating"] = "ne"
    else:
        options["attributes"] = ["low_rating"]
    with pytest.raises(ValueError):
        mine(mining_frame, tmp_path, **options)


def test_ambiguous_numeric_category_is_rejected():
    assert category_label(1.0, {"1", "2"}) == "1"
    assert category_label("01", {"01", "1"}) == "01"
    with pytest.raises(ValueError, match="jednoznačný"):
        category_label(1.0, {"01", "1"})
    with pytest.raises(ValueError, match="jednoznačný"):
        category_label("C", {"A", "B"})
