from copy import deepcopy

import pandas as pd
import pytest

from olist_project.export import draw_cf_histogram, select_cf_examples, select_ft_examples


def test_ft_selection_uses_discovery_and_strict_jaccard_boundary():
    discovery = pd.DataFrame({"cohort": ["discovery"] * 100, "all": ["yes"] * 100,
                              "almost": ["yes"] * 96 + ["no"] * 4,
                              "boundary": ["yes"] * 95 + ["no"] * 5,
                              "tail": ["no"] * 95 + ["yes"] * 5})
    rules = [{"rule_id": i, "condition": {column: "yes"}, "base": base, "lift": 2,
              "control": {"stable_thresholds": False}}
             for i, column, base in [(1, "all", 100), (2, "almost", 96), (3, "boundary", 95), (4, "tail", 5)]]
    original = deepcopy(rules)
    chosen = select_ft_examples(list(reversed(rules)), discovery)
    assert [rule["rule_id"] for rule in chosen] == [1, 3, 4]
    chosen[0]["control"]["stable_thresholds"] = True
    assert rules == original
    for rule in rules:
        rule["control"] = {"stable_thresholds": True, "base": 10000000 - rule["rule_id"]}
    assert [rule["rule_id"] for rule in select_ft_examples(rules, discovery)] == [1, 3, 4]
    discovery.loc[0, "cohort"] = "control"
    with pytest.raises(ValueError, match="pouze discovery"):
        select_ft_examples(rules, discovery)


def test_shorter_ft_condition_has_priority_over_larger_base_and_lift():
    frame = pd.DataFrame({"cohort": ["discovery"] * 4, "x": ["a", "a", "b", "b"], "y": ["a", "b", "a", "b"]})
    rules = [{"rule_id": 2, "condition": {"x": "a", "y": "a"}, "base": 999, "lift": 100},
             {"rule_id": 1, "condition": {"x": "a"}, "base": 1, "lift": 2}]
    assert [rule["rule_id"] for rule in select_ft_examples(rules, frame)] == [1, 2]


def test_cf_selection_uses_selected_flag_and_canonical_ties_only():
    rules = [{"rule_id": i, "condition": {"state": value}, "segment_n": 100, "selected": True,
              "control": {"stable_thresholds": i % 2 == 0}} for i, value in [(4, "D"), (2, "B"), (3, "C"), (1, "A")]]
    rules.append({"rule_id": 0, "condition": {"state": "0"}, "segment_n": 100000, "selected": False})
    assert [rule["rule_id"] for rule in select_cf_examples(rules)] == [1, 2, 3]
    assert [rule["rule_id"] for rule in select_cf_examples(list(reversed(rules)))] == [1, 2, 3]
    assert select_cf_examples([]) == []


def test_cf_empty_plot_has_no_previous_bars():
    figure = draw_cf_histogram({"cf": []})
    assert not figure.axes[0].patches
    assert "Žádná skupina" in figure.axes[0].texts[0].get_text()
    figure.clear()
