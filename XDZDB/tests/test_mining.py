import json
import pandas as pd
import pytest
from olist.mining import mine_4ft
from olist.mining import category_label
from olist.mining import histogram_metrics, verify_histogram
from olist.mining import mine_cf
from olist.mining import align_histogram
from olist.mining import fourfold_metrics, verify_fourfold
from copy import deepcopy
from olist.mining import evaluate_control


@pytest.fixture
def mining_frame():
    return pd.DataFrame({
        "segment": ["A"] * 400 + ["B"] * 600,
        "low_rating": ["ano"] * 240 + ["ne"] * 160 + ["ano"] * 60 + ["ne"] * 540,
    })


def mine_ft_case(frame, tmp_path, **options):
    parameters = {"attributes": ["segment"], "quantifiers": {"Base": 100, "conf": 0.25, "aad": 0.5},
                  "max_length": 1, "log_path": tmp_path / "ft.log"}
    parameters.update(options)
    return mine_4ft(frame, **parameters)


def test_real_cleverminer_matches_hand_calculated_table(mining_frame, tmp_path):
    before = mining_frame.copy(deep=True)
    result = mine_ft_case(mining_frame, tmp_path)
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
    result = mine_ft_case(mining_frame, tmp_path)
    assert result["rules"][0]["condition"] == {"segment": "1"}
    assert result["rules"][0]["fourfold"] == [240, 160, 60, 540]


def test_real_miner_can_return_no_rules(mining_frame, tmp_path):
    result = mine_ft_case(mining_frame, tmp_path, quantifiers={"Base": 1001, "conf": 0.25, "aad": 0.5})
    assert result["rule_count"] == result["verified_rule_count"] == 0
    assert result["rules"] == []
    assert "Starting to mine rules" in (tmp_path / "ft.log").read_text()


def test_real_conjunctions_use_declared_singleton_categories(mining_frame, tmp_path):
    mining_frame["other"] = ["X", "Y"] * 500
    result = mine_ft_case(mining_frame, tmp_path, attributes=["segment", "other"], max_length=2)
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
        mine_ft_case(mining_frame, tmp_path, **options)


def test_ambiguous_numeric_category_is_rejected():
    assert category_label(1.0, {"1", "2"}) == "1"
    assert category_label("01", {"01", "1"}) == "01"
    with pytest.raises(ValueError, match="jednoznačný"):
        category_label(1.0, {"01", "1"})
    with pytest.raises(ValueError, match="jednoznačný"):
        category_label("C", {"A", "B"})


ORDER = ["0-7", "8-14", "15-21", "22+"]


@pytest.fixture
def cf_frame():
    return pd.DataFrame({
        "segment": ["A"] * 400 + ["B"] * 600,
        "delivery_band": ["0-7"] * 320 + ["8-14"] * 80 + ["0-7"] * 180
                         + ["8-14"] * 220 + ["15-21"] * 100 + ["22+"] * 100,
    })


def mine_cf_case(frame, tmp_path, **options):
    arguments = {"attributes": ["segment"], "quantifiers": {"Base": 300, "RelMax": 0.7},
                 "max_length": 1, "target_order": ORDER, "log_path": tmp_path / "cf.log"}
    arguments.update(options)
    return mine_cf(frame, **arguments)


def test_real_cf_miner_matches_hand_calculated_histogram(cf_frame, tmp_path):
    before = cf_frame.copy(deep=True)
    result = mine_cf_case(cf_frame, tmp_path)
    assert result["rule_count"] == result["verified_rule_count"] == result["selected_count"] == 1
    rule = result["rules"][0]
    assert rule["condition"] == {"segment": "A"}
    assert rule["histogram"] == dict(zip(ORDER, [320, 80, 0, 0]))
    assert rule["reference_histogram"] == dict(zip(ORDER, [500, 300, 100, 100]))
    assert rule["base"] == rule["segment_n"] == 400
    assert rule["population_n"] == 1000 and rule["support"] == 0.4
    assert rule["dominant_band"] == "0-7" and rule["dominant_share"] == 0.8
    assert rule["reference_share"] == 0.5
    assert rule["difference_pp"] == pytest.approx(30)
    assert rule["selected"] is True
    assert result["parameters"]["quantifiers"] == {"Base": 300, "RelMax": 0.7}
    assert "min_difference" not in result["parameters"]
    assert "Starting to mine rules" in (tmp_path / "cf.log").read_text()
    pd.testing.assert_frame_equal(cf_frame, before)
    json.dumps(result, allow_nan=False)


def test_postfilter_does_not_remove_library_findings(cf_frame, tmp_path):
    relaxed = mine_cf_case(cf_frame, tmp_path)
    strict = mine_cf_case(cf_frame, tmp_path, min_difference=0.4)
    assert relaxed["parameters"] == strict["parameters"]
    assert relaxed["rule_count"] == strict["rule_count"] == 1
    assert relaxed["selected_count"] == 1 and strict["selected_count"] == 0
    assert strict["rules"][0]["selected"] is False
    assert strict["rules"][0]["histogram"] == relaxed["rules"][0]["histogram"]


def test_cf_base_is_entire_segment_not_dominant_band(cf_frame, tmp_path):
    result = mine_cf_case(cf_frame, tmp_path, quantifiers={"Base": 350, "RelMax": 0.7})
    assert result["rule_count"] == 1
    assert result["rules"][0]["base"] == 400
    assert max(result["rules"][0]["histogram"].values()) == 320


def test_real_cf_zero_findings_are_valid(cf_frame, tmp_path):
    result = mine_cf_case(cf_frame, tmp_path, quantifiers={"Base": 1001, "RelMax": 0.7})
    assert result["rule_count"] == result["verified_rule_count"] == result["selected_count"] == 0
    assert result["rules"] == []
    assert result["reference_shares"]["0-7"] == 0.5


def test_absent_target_band_is_exported_with_zero(cf_frame, tmp_path):
    cf_frame["delivery_band"] = cf_frame.delivery_band.replace({"22+": "15-21"})
    result = mine_cf_case(cf_frame, tmp_path)
    assert set(result["library_target_order"]) == set(ORDER[:3])
    assert result["reference_histogram"]["22+"] == 0
    assert len(result["rules"][0]["library_histogram"]) == 3
    assert result["rules"][0]["histogram"] == dict(zip(ORDER, [320, 80, 0, 0]))


def test_real_cf_numeric_conditions_and_conjunctions(cf_frame, tmp_path):
    cf_frame["segment"] = cf_frame.segment.map({"A": "1", "B": "2"})
    cf_frame["other"] = ["X", "Y"] * 500
    result = mine_cf_case(cf_frame, tmp_path, attributes=["segment", "other"], max_length=2,
                  quantifiers={"Base": 150, "RelMax": 0.7})
    conditions = [rule["condition"] for rule in result["rules"]]
    assert {"segment": "1", "other": "X"} in conditions
    assert {"segment": "1", "other": "Y"} in conditions
    assert all(1 <= len(condition) <= 2 for condition in conditions)


def test_histogram_alignment_uses_names_and_pads_absent_bands():
    assert align_histogram([80, 320], ["8-14", "0-7"], ORDER) == dict(zip(ORDER, [320, 80, 0, 0]))
    assert align_histogram([0, 0, 80, 320], ORDER[::-1], ORDER) == dict(zip(ORDER, [320, 80, 0, 0]))


@pytest.mark.parametrize("counts,labels", [([1], ORDER), ([-1], ["0-7"]), ([1, 2], ["0-7", "0-7"]), ([1], ["unknown"])])
def test_invalid_library_histogram_is_rejected(counts, labels):
    with pytest.raises(ValueError):
        align_histogram(counts, labels, ORDER)


@pytest.mark.parametrize("fault", ["empty", "column", "missing", "target_in_condition", "unknown_band"])
def test_invalid_cf_input_is_rejected(cf_frame, tmp_path, fault):
    options = {}
    if fault == "empty":
        cf_frame = cf_frame.iloc[:0]
    elif fault == "column":
        cf_frame = cf_frame.drop(columns="segment")
    elif fault == "missing":
        cf_frame.loc[0, "delivery_band"] = None
    elif fault == "target_in_condition":
        options["attributes"] = ["delivery_band"]
    else:
        cf_frame.loc[0, "delivery_band"] = "unknown"
    with pytest.raises(ValueError):
        mine_cf_case(cf_frame, tmp_path, **options)


@pytest.mark.parametrize("fault", ["histogram", "base", "rel_base", "max", "rel_max", "threshold"])
def test_wrong_cf_metrics_or_threshold_cannot_pass_verification(cf_frame, fault):
    metrics = histogram_metrics(cf_frame, {"segment": "A"}, "delivery_band", ORDER, 0.15, 1e-12)
    histogram = dict(zip(ORDER, [320, 80, 0, 0]))
    quantifiers = {"base": 400, "rel_base": 0.4, "max": 320, "rel_max": 0.8}
    thresholds = {"Base": 300, "RelMax": 0.7}
    if fault == "histogram":
        histogram["0-7"] -= 1
    elif fault == "threshold":
        thresholds["RelMax"] = 0.9
    else:
        quantifiers[fault] += 0.01
    with pytest.raises(ValueError):
        verify_histogram(metrics, histogram, quantifiers, thresholds, 1e-12)


def test_empty_segment_has_null_rates_and_stable_tie_breaking(cf_frame):
    empty = histogram_metrics(cf_frame, {"segment": "C"}, "delivery_band", ORDER, 0.15, 1e-12)
    assert list(empty["histogram"].values()) == [0, 0, 0, 0]
    assert empty["dominant_band"] is empty["dominant_share"] is empty["difference_pp"] is None
    assert empty["selected"] is False
    tied = pd.DataFrame({"delivery_band": ["8-14", "0-7"]}, index=[9, 3])
    assert histogram_metrics(tied, {}, "delivery_band", ORDER, 0.15, 1e-12)["dominant_band"] == "0-7"
    json.dumps(empty, allow_nan=False)


def test_postfilter_boundary_uses_declared_tolerance(cf_frame):
    assert histogram_metrics(cf_frame, {"segment": "A"}, "delivery_band", ORDER, 0.3 + 1e-13, 1e-12)["selected"]
    assert not histogram_metrics(cf_frame, {"segment": "A"}, "delivery_band", ORDER, 0.3 + 2e-12, 1e-12)["selected"]


def test_fourfold_with_nondefault_index_and_conjunction():
    frame = pd.DataFrame({"x": ["A", "A", "A", "B"], "y": ["X", "X", "Y", "X"],
                          "target": ["ano", "ne", "ano", "ne"]}, index=[8, 2, 7, 5])
    result = fourfold_metrics(frame, {"x": "A", "y": "X"}, "target", "ano")
    assert result["fourfold"] == [1, 1, 1, 1]
    assert result["confidence"] == 0.5 and result["lift"] == 1


def test_undefined_metrics_are_null_not_infinity_or_zero():
    frame = pd.DataFrame({"x": ["A"], "target": ["ne"]})
    result = fourfold_metrics(frame, {"x": "B"}, "target", "ano")
    assert result["fourfold"] == [0, 0, 0, 1]
    assert result["reference"] == 0
    assert result["confidence"] is result["lift"] is result["aad"] is None
    empty = fourfold_metrics(frame.iloc[:0], {"x": "A"}, "target", "ano")
    assert empty["support"] is empty["reference"] is None


def test_missing_target_cannot_be_counted_as_negative():
    frame = pd.DataFrame({"x": ["A"], "target": [None]})
    with pytest.raises(ValueError, match="známé"):
        fourfold_metrics(frame, {"x": "A"}, "target", "ano")


@pytest.mark.parametrize("fault", ["fourfold", "base", "rel_base", "conf", "aad", "nonfinite", "threshold"])
def test_mismatched_library_result_or_threshold_is_rejected(fault):
    frame = pd.DataFrame({"x": ["A", "A", "B", "B"], "target": ["ano", "ano", "ne", "ne"]})
    metrics = fourfold_metrics(frame, {"x": "A"}, "target", "ano")
    cells = [2, 0, 0, 2]
    library = {"base": 2, "rel_base": 0.5, "conf": 1.0, "aad": 1.0}
    thresholds = {"Base": 1, "conf": 0.25, "aad": 0.5}
    if fault == "fourfold":
        cells = [2, 0, 1, 1]
    elif fault == "threshold":
        thresholds["Base"] = 3
    elif fault == "nonfinite":
        library["conf"] = float("nan")
    else:
        library[fault] += 0.01
    with pytest.raises(ValueError):
        verify_fourfold(metrics, cells, library, thresholds, 1e-12)


ORDER = ["0-7", "8-14", "15-21", "22+"]


FT_TASK = {"attributes": ["segment"], "max_length": 1, "quantifiers": {"Base": 100, "conf": .25, "aad": .5},
           "target": {"name": "low_rating", "value": "ano"}}


CF_TASK = {"attributes": ["segment"], "max_length": 1, "quantifiers": {"Base": 300, "RelMax": .7},
           "target": "delivery_band", "target_order": ORDER, "min_difference": .15}


def ft_result():
    return {"rule_count": 1, "rules": [{"condition": {"segment": "A"}, "conclusion": {"low_rating": "ano"},
                                      "confidence": .6, "reference": .3, "fourfold": [240, 160, 60, 540]}]}


def cf_result():
    return {"rule_count": 1, "selected_count": 1, "rules": [{"condition": {"segment": "A"}, "dominant_band": "0-7",
                                                          "selected": True, "histogram": dict(zip(ORDER, [320, 80, 0, 0]))}]}


def test_ft_control_recomputes_reference_and_all_thresholds_without_mutating_discovery():
    frame = pd.DataFrame({"segment": ["A"] * 100 + ["B"] * 200,
                          "low_rating": ["ano"] * 40 + ["ne"] * 60 + ["ano"] * 20 + ["ne"] * 180})
    discovery = ft_result()
    before = deepcopy(discovery)
    result = evaluate_control(discovery, frame, FT_TASK, 1e-12, kind="ft")
    control = result["rules"][0]["control"]
    assert discovery == before
    assert result["rules"][0]["confidence"] == .6
    assert control["fourfold"] == [40, 60, 20, 180]
    assert control["confidence"] == .4 and control["reference"] == .2 and control["lift"] == 2
    assert control["thresholds_passed"] == {"Base": False, "conf": True, "aad": True}
    assert control["stable_thresholds"] is False
    assert result["control"] == {"status": "available", "reason": None, "population_n": 300, "evaluated_rules": 1, "stable_rules": 0}
    assert len(result["rules"]) == 1 and result["rules"][0]["condition"] == {"segment": "A"}


def test_ft_stability_includes_exact_base_boundary():
    frame = pd.DataFrame({"segment": ["A"] * 100 + ["B"] * 200,
                          "low_rating": ["ano"] * 40 + ["ne"] * 60 + ["ano"] * 20 + ["ne"] * 180})
    task = deepcopy(FT_TASK)
    task["quantifiers"]["Base"] = 40
    result = evaluate_control(ft_result(), frame, task, 1e-12, kind="ft")
    assert result["rules"][0]["control"]["stable_thresholds"] is True
    assert result["control"]["stable_rules"] == 1


@pytest.mark.parametrize("kind,discovery,task", [("ft", ft_result(), FT_TASK), ("cf", cf_result(), CF_TASK)])
def test_empty_control_is_unavailable_without_fabricated_metrics(kind, discovery, task):
    result = evaluate_control(discovery, pd.DataFrame(), task, 1e-12, kind=kind)
    control = result["rules"][0]["control"]
    assert control["status"] == result["control"]["status"] == "unavailable"
    assert control["reason"] and control["stable_thresholds"] is None
    assert result["control"]["stable_rules"] is None
    assert result["control"]["evaluated_rules"] == 0
    assert "fourfold" not in control and "histogram" not in control
    json.dumps(result, allow_nan=False)


def test_absent_ft_segment_has_null_conditional_rates():
    frame = pd.DataFrame({"segment": ["B"] * 200, "low_rating": ["ano"] * 20 + ["ne"] * 180})
    control = evaluate_control(ft_result(), frame, FT_TASK, 1e-12, kind="ft")["rules"][0]["control"]
    assert control["status"] == "available" and control["fourfold"] == [0, 0, 20, 180]
    assert control["segment_n"] == 0
    assert control["confidence"] is control["lift"] is control["aad"] is None
    assert control["stable_thresholds"] is False


def test_cf_control_keeps_discovery_band_even_when_another_band_dominates():
    frame = pd.DataFrame({"segment": ["A"] * 100 + ["B"] * 100,
                          "delivery_band": ["0-7"] * 20 + ["8-14"] * 80 + ["0-7"] * 80 + ["8-14"] * 20})
    discovery = cf_result()
    before = deepcopy(discovery)
    result = evaluate_control(discovery, frame, CF_TASK, 1e-12, kind="cf")
    assert discovery == before
    rule = result["rules"][0]
    control = rule["control"]
    assert control["dominant_band"] == "0-7"
    assert control["dominant_share"] == .2 and control["reference_share"] == .5
    assert control["difference_pp"] == pytest.approx(-30)
    assert control["shares"]["8-14"] == .8
    assert rule["selected"] is True and control["selected"] is False
    assert control["stable_thresholds"] is False


def test_high_cf_share_cannot_hide_failed_absolute_base():
    frame = pd.DataFrame({"segment": ["A"] * 252 + ["B"] * 748,
                          "delivery_band": ["0-7"] * 203 + ["8-14"] * 49 + ["0-7"] * 147 + ["8-14"] * 601})
    control = evaluate_control(cf_result(), frame, CF_TASK, 1e-12, kind="cf")["rules"][0]["control"]
    assert control["base"] == 252 and control["dominant_share"] == pytest.approx(203 / 252)
    assert control["reference_share"] == .35
    assert control["thresholds_passed"] == {"Base": False, "RelMax": True, "min_difference": True}
    assert control["stable_thresholds"] is False


def test_absent_cf_segment_keeps_fixed_band_and_null_share():
    frame = pd.DataFrame({"segment": ["B", "B"], "delivery_band": ["0-7", "8-14"]})
    control = evaluate_control(cf_result(), frame, CF_TASK, 1e-12, kind="cf")["rules"][0]["control"]
    assert control["histogram"] == dict(zip(ORDER, [0, 0, 0, 0]))
    assert control["dominant_band"] == "0-7" and control["reference_share"] == .5
    assert control["dominant_share"] is control["difference_pp"] is None
    assert control["stable_thresholds"] is False
    json.dumps(control, allow_nan=False)


@pytest.mark.parametrize("fault", ["condition", "conclusion", "band"])
def test_control_rejects_changed_hypothesis_even_without_control_rows(fault):
    discovery = cf_result() if fault == "band" else ft_result()
    if fault == "condition":
        discovery["rules"][0]["condition"] = {"new_attribute": "X"}
    elif fault == "conclusion":
        discovery["rules"][0]["conclusion"] = {"low_rating": "ne"}
    else:
        discovery["rules"][0]["dominant_band"] = None
    with pytest.raises(ValueError):
        evaluate_control(discovery, pd.DataFrame(), CF_TASK if fault == "band" else FT_TASK,
                         1e-12, kind="cf" if fault == "band" else "ft")
