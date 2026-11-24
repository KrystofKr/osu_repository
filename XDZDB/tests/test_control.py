from copy import deepcopy
import json

import pandas as pd
import pytest

from olist_project.evaluate import evaluate_control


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
