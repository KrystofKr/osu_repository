import json

import pandas as pd
import pytest

from olist_project.diagnostics import review_filter_diagnostics, valid_review_scores
from olist_project.explore import delivery_summary, rating_summary, select_discovery


DELAY_LEVELS = ["before", "on_time", "late_1_3", "late_4_7", "late_8_plus", "Missing"]


@pytest.fixture
def orders():
    return pd.DataFrame({
        "order_id": list("abcdefghi"),
        "delivery_eligible": [True, True, True, True, True, False, True, True, True],
        "review_eligible": [True, True, True, True, False, False, False, False, False],
        "review_after_delivery_eligible": [True, False, False, True, False, False, False, False, False],
        "review_timing": ["at_or_after_delivery", "before_delivery", "before_delivery", "at_or_after_delivery"] + ["Missing"] * 5,
        "review_score": pd.Series(["1", "2", "5", "4", None, "1", "9", "1.5", "1"], dtype="string"),
        "delay_band": pd.Series(["late_8_plus"] * 3 + ["before"] + ["late_8_plus"] * 4 + [None], dtype="string"),
        "cohort": pd.Series(["discovery", "discovery", "control", "control"] + ["discovery"] * 5, dtype="string"),
        "customer_state": pd.Series(["SP", "SP", "RJ", "RJ", "SP", "SP", "SP", "SP", "RJ"], dtype="string"),
        "delivery_days": [10, 12, 20, 4, 7, None, 8, 9, 1],
    })


def test_diagnostic_counts_and_denominators(orders):
    result = review_filter_diagnostics(orders, DELAY_LEVELS)["selection"]["periods"]
    all_rows = result["all"]
    assert all_rows["delivery_n"] == 8
    assert all_rows["without_valid_score_n"] == 3
    assert all_rows["scored_delivery_n"] == 5
    assert all_rows["without_valid_promise_n"] == 1
    assert all_rows["before_filter_n"] == 4
    assert all_rows["retained_n"] == 2
    assert all_rows["excluded_n"] == 2
    assert all_rows["low_n_before"] == 2
    assert all_rows["low_n_retained"] == 1
    assert all_rows["low_n_excluded"] == 1
    assert all_rows["retained_fraction"] == 1 / 2
    assert all_rows["low_share_before"] == 1 / 2
    assert all_rows["low_share_retained"] == 1 / 2
    assert all_rows["low_share_excluded"] == 1 / 2
    assert all_rows["timing_counts"] == {"before_delivery": 2, "at_or_after_delivery": 2, "Missing": 0}
    late = next(row for row in all_rows["rows"] if row["delay_band"] == "late_8_plus")
    assert late["before_filter_n"] == 3 and late["retained_n"] == 1
    assert late["low_share_before"] == 2 / 3
    assert late["low_share_retained"] == 1
    assert late["low_share_excluded"] == 1 / 2
    missing = next(row for row in all_rows["rows"] if row["delay_band"] == "Missing")
    assert missing["before_filter_n"] == 0 and missing["retained_n"] == 0
    assert missing["low_share_retained"] is None


def test_periods_and_bands_partition_counts(orders):
    periods = review_filter_diagnostics(orders, DELAY_LEVELS)["selection"]["periods"]
    assert periods["discovery"]["before_filter_n"] == 2
    assert periods["control"]["before_filter_n"] == 2
    assert periods["discovery"]["low_share_before"] == 1
    assert periods["control"]["low_share_before"] == 0
    for column in ("before_filter_n", "retained_n", "excluded_n", "low_n_before", "low_n_retained", "low_n_excluded"):
        assert periods["all"][column] == periods["discovery"][column] + periods["control"][column]
        for period in periods.values():
            assert period[column] == sum(row[column] for row in period["rows"])


def test_no_unknown_score_is_counted_as_satisfaction(orders):
    orders["review_score"] = pd.NA
    periods = review_filter_diagnostics(orders, DELAY_LEVELS)["selection"]["periods"]
    assert periods["all"]["delivery_n"] == 8
    assert periods["all"]["before_filter_n"] == 0
    assert periods["all"]["low_share_before"] is None
    assert periods["all"]["low_share_retained"] is None


def test_empty_periods_have_null_rates_and_strict_json(orders):
    diagnostic = review_filter_diagnostics(orders.iloc[:0], DELAY_LEVELS)
    json.dumps(diagnostic, allow_nan=False)
    for period in diagnostic["selection"]["periods"].values():
        assert period["before_filter_n"] == 0
        assert period["retained_fraction"] is None
        assert all(row["low_share_before"] is None for row in period["rows"])


def test_diagnostic_does_not_mutate_input(orders):
    before = orders.copy(deep=True)
    review_filter_diagnostics(orders, DELAY_LEVELS)
    pd.testing.assert_frame_equal(orders, before)


def test_undeclared_band_cannot_disappear_from_totals(orders):
    orders.loc[0, "delay_band"] = "new_band"
    with pytest.raises(ValueError, match="nedeklarované"):
        review_filter_diagnostics(orders, DELAY_LEVELS)


def test_score_validation_keeps_only_whole_scores(orders):
    assert valid_review_scores(orders).dropna().tolist() == [1, 2, 5, 4, 1, 1]


def test_discovery_state_filter_and_empty_selection(orders):
    selected = select_discovery(orders, " sp ")
    assert selected.order_id.tolist() == list("abefgh")
    assert select_discovery(orders, "ZZ").empty
    assert select_discovery(orders).order_id.tolist() == list("abefghi")
    selected.loc[0, "customer_state"] = "RJ"
    assert orders.loc[0, "customer_state"] == "SP"


def test_rating_summary_uses_valid_score_denominator(orders):
    summary = rating_summary(orders, "customer_state", ["SP", "RJ", "AC"]).set_index("customer_state")
    assert summary.loc["SP", "orders_n"] == 6
    assert summary.loc["SP", "rated_n"] == 3
    assert summary.loc["SP", "low_n"] == 3
    assert summary.loc["SP", "low_share"] == 1
    assert summary.loc["RJ", "rated_n"] == 3
    assert summary.loc["RJ", "low_share"] == 1 / 3
    assert summary.loc["AC", "orders_n"] == 0
    assert pd.isna(summary.loc["AC", "low_share"])


def test_delivery_median_reports_known_count_and_missing_group(orders):
    orders.loc[0, "customer_state"] = pd.NA
    summary = delivery_summary(orders, "customer_state", ["SP", "RJ", "Missing", "AC"]).set_index("customer_state")
    assert summary.loc["SP", "orders_n"] == 5
    assert summary.loc["SP", "delivery_known_n"] == 4
    assert summary.loc["SP", "median_delivery_days"] == 8.5
    assert summary.loc["Missing", "delivery_known_n"] == 1
    assert summary.loc["Missing", "median_delivery_days"] == 10
    assert pd.isna(summary.loc["AC", "median_delivery_days"])


def test_unknown_answer_time_is_reported_separately_from_before_delivery(orders):
    orders.loc[1, "review_timing"] = "Missing"
    period = review_filter_diagnostics(orders, DELAY_LEVELS)["selection"]["periods"]["all"]
    assert period["before_filter_n"] == 4
    assert period["retained_n"] == 2
    assert period["timing_counts"] == {"before_delivery": 1, "at_or_after_delivery": 2, "Missing": 1}
