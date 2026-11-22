from copy import deepcopy
import sqlite3

import numpy as np
import pandas as pd
import pytest

from olist_project.analytical import build_analytical, prepare_dataset
from olist_project.features import (
    CATEGORY_COLUMNS, fit_categories, prepare_features, read_categorized_csv,
    select_populations, transform_categories,
)
from olist_project.io import read_json, write_json
from olist_project.prepare import validate_tables


DAY_NS = 86_400 * 10**9


@pytest.fixture
def orders(analytical_tables):
    base = build_analytical(validate_tables(analytical_tables)).orders.iloc[[0]]
    result = pd.concat([base] * 10, ignore_index=True)
    purchase = pd.Series(pd.date_range("2018-01-01 12:00:00", periods=10))
    result["order_id"] = pd.Series([f"o{i:02}" for i in range(10)], dtype="string")
    result["order_purchase_timestamp"] = purchase
    result["order_delivered_customer_date"] = purchase + pd.Timedelta(5 * DAY_NS, unit="ns")
    result["order_estimated_delivery_date"] = purchase.dt.normalize() + pd.Timedelta(7 * DAY_NS, unit="ns")
    result["review_answer_timestamp"] = purchase + pd.Timedelta(6 * DAY_NS, unit="ns")
    result["delivery_days"] = pd.Series([5] * 10, dtype="Int64")
    result["promised_days"] = pd.Series([7] * 10, dtype="Int64")
    result["goods_value"] = pd.Series(range(10, 101, 10), dtype="Float64")
    result["goods_value_cents"] = (result["goods_value"] * 100).astype("Int64")
    result["main_category"] = pd.Series([
        "alpha", "beta", "alpha", "beta", "gamma", "alpha", "beta", "gamma", "control_only", "control_only",
    ], dtype="string")
    return result


def fitted(orders):
    selected, _ = select_populations(orders)
    return selected, fit_categories(selected)


def test_population_filters_and_recorded_flow(orders):
    orders.loc[0, "order_status"] = "canceled"
    orders.loc[1, "order_purchase_timestamp"] = pd.NaT
    orders.loc[2, "order_delivered_customer_date"] = pd.NaT
    orders.loc[3, "delivery_days"] = -1
    orders.loc[3, "order_delivered_customer_date"] = orders.loc[3, "order_purchase_timestamp"] - pd.Timedelta(DAY_NS, unit="ns")
    orders.loc[4, "review_score"] = pd.NA
    orders.loc[5, "review_answer_timestamp"] = orders.loc[5, "order_delivered_customer_date"] - pd.Timedelta(10**9, unit="ns")
    orders.loc[6, "order_estimated_delivery_date"] = pd.NaT
    orders.loc[7, "promised_days"] = -1
    result, audit = select_populations(orders)
    assert result.index[result["delivery_eligible"]].tolist() == [4, 5, 6, 7, 8, 9]
    assert result.index[result["review_eligible"]].tolist() == [5, 8, 9]
    assert result.index[result["review_after_delivery_eligible"]].tolist() == [8, 9]
    assert [step["remaining"] for step in audit["delivery_flow"]] == [10, 9, 7, 6]
    assert [step["removed"] for step in audit["delivery_flow"]] == [0, 1, 2, 1]
    assert [step["remaining"] for step in audit["review_flow"]] == [6, 5, 3]
    assert [step["removed"] for step in audit["review_flow"]] == [4, 1, 2]
    assert [step["remaining"] for step in audit["review_after_delivery_flow"]] == [3, 2]
    assert [step["removed"] for step in audit["review_after_delivery_flow"]] == [7, 1]


def test_review_accepts_equal_delivery_time_and_same_day_promise(orders):
    orders.loc[0, "review_answer_timestamp"] = orders.loc[0, "order_delivered_customer_date"]
    orders.loc[0, "order_estimated_delivery_date"] = orders.loc[0, "order_purchase_timestamp"].normalize()
    orders.loc[0, "promised_days"] = 0
    orders.loc[0, "delivery_before_carrier"] = True
    result, _ = select_populations(orders)
    assert result.loc[0, "review_eligible"]
    assert result.loc[0, "review_after_delivery_eligible"]


def test_fit_uses_discovery_delivery_only(orders):
    selected, model = fitted(orders)
    assert model["cutoff"] == "2018-01-08"
    assert model["price_cuts"] == [27.5, 45, 62.5]
    assert model["top_categories"] == ["alpha", "beta", "gamma"]
    assert model["fit_rows"] == 8
    assert model["counts"]["P_delivery"] == {"discovery": 8, "control": 2}
    selected.loc[8:, "goods_value"] = 1e12
    selected.loc[8:, "main_category"] = "held_out"
    selected.loc[8:, "customer_state"] = "RJ"
    assert fit_categories(selected) == model
    changed = transform_categories(selected, model)
    assert changed.loc[8:, "goods_value_band"].tolist() == ["price_4", "price_4"]
    assert changed.loc[8:, "main_category_group"].tolist() == ["Other", "Other"]
    assert changed.loc[8, "customer_state"] == "RJ"
    assert "RJ" in model["categories"]["customer_state"]


def test_fit_does_not_use_non_delivery_orders(orders):
    selected, original = fitted(orders)
    extra = selected.iloc[[0]].copy()
    extra["order_id"] = "unavailable_order"
    extra["goods_value"] = 1e12
    extra["main_category"] = "unavailable_category"
    extra["delivery_eligible"] = False
    extra["review_eligible"] = False
    extra["review_after_delivery_eligible"] = False
    combined = pd.concat([selected, extra], ignore_index=True)
    assert fit_categories(combined) == original


def test_date_split_never_separates_purchases_from_same_day(orders):
    orders["order_purchase_timestamp"] = pd.to_datetime(
        ["2018-01-01 12:00:00"] * 6 + ["2018-01-02 23:59:59"] * 3 + ["2018-01-03 01:00:00"]
    )
    selected, model = fitted(orders)
    transformed = transform_categories(selected, model)
    assert model["cutoff"] == "2018-01-02"
    assert model["counts"]["P_delivery"] == {"discovery": 9, "control": 1}
    assert transformed.loc[6:8, "cohort"].tolist() == ["discovery"] * 3


def test_both_populations_share_the_delivery_cutoff(orders):
    orders.loc[1:, "review_score"] = pd.NA
    result = prepare_features(orders)
    assert result.categories["cutoff"] == "2018-01-08"
    assert result.categories["counts"]["P_review"] == {"discovery": 1, "control": 0}
    assert not result.categories["stability_available"]
    assert not result.categories["stability_by_population"]["P_review"]
    assert "P_review" in result.categories["control_unavailable_reasons"]


def test_empty_control_is_reported_without_invented_metrics(orders):
    orders["order_purchase_timestamp"] = pd.Timestamp("2018-01-01 12:00:00")
    result = prepare_features(orders)
    assert not result.categories["stability_available"]
    assert result.categories["counts"]["P_delivery"] == {"discovery": 10, "control": 0}
    assert result.categorized["cohort"].eq("discovery").all()


@pytest.mark.parametrize("fraction", [0, -0.1, 1.1, float("nan")])
def test_invalid_discovery_fraction_is_rejected(orders, fraction):
    selected, _ = select_populations(orders)
    with pytest.raises(ValueError, match="Podíl"):
        fit_categories(selected, fraction)


def test_fit_requires_delivery_population(orders):
    orders["order_status"] = "canceled"
    selected, _ = select_populations(orders)
    with pytest.raises(ValueError, match="bez způsobilých"):
        fit_categories(selected)


def test_constant_prices_have_one_known_band(orders):
    orders.loc[:7, "goods_value"] = 100
    selected, model = fitted(orders)
    assert model["price_cuts"] == []
    assert model["categories"]["goods_value_band"] == ["price_1", "Missing"]
    assert transform_categories(selected, model)["goods_value_band"].eq("price_1").all()


def test_duplicate_quantiles_are_removed(orders):
    orders.loc[:7, "goods_value"] = [1, 1, 1, 1, 1, 1, 2, 2]
    selected, model = fitted(orders)
    assert model["price_cuts"] == [1, 1.25]
    assert len(set(model["price_cuts"])) == len(model["price_cuts"])
    assert transform_categories(selected, model)["goods_value_band"].notna().all()


def test_all_missing_training_prices_are_explicit(orders):
    orders.loc[:7, "goods_value"] = pd.NA
    selected, model = fitted(orders)
    assert model["fit_price_rows"] == 0 and model["price_cuts"] == []
    assert transform_categories(selected, model).loc[:7, "goods_value_band"].eq("Missing").all()


@pytest.mark.parametrize("column,band,values,expected", [
    ("delivery_days", "delivery_band", [0, 7, 8, 14, 15, 21, 22, None, -1],
     ["0-7", "0-7", "8-14", "8-14", "15-21", "15-21", "22+", "<NA>", "<NA>"]),
    ("delay_days", "delay_band", [-1, 0, 1, 3, 4, 7, 8, None],
     ["before", "on_time", "late_1_3", "late_1_3", "late_4_7", "late_4_7", "late_8_plus", "Missing"]),
    ("freight_ratio", "freight_ratio_band", [0, .1, np.nextafter(.1, 1), .2, .3, np.nextafter(.3, 1), None, -1],
     ["0-10%", "0-10%", "10-20%", "10-20%", "20-30%", "30%+", "Missing", "Missing"]),
    ("item_count", "item_count_band", [1, 2, 3, 100, 0, None], ["1", "2", "3+", "3+", "Missing", "Missing"]),
    ("seller_count", "seller_count_band", [1, 2, 10, 0, None], ["1", "2+", "2+", "Missing", "Missing"]),
    ("max_installments", "installments_band", [0, 1, 2, 3, 4, 6, 7, None],
     ["0-1", "0-1", "2-3", "2-3", "4-6", "4-6", "7+", "Missing"]),
    ("cross_state_item_share", "cross_state_band", [0, .5, 1, None, -1, 2],
     ["none", "some", "all", "Missing", "Missing", "Missing"]),
])
def test_band_boundaries(orders, column, band, values, expected):
    selected, model = fitted(orders)
    sample = selected.iloc[[0] * len(values)].reset_index(drop=True)
    sample[column] = pd.Series(values, dtype="Float64")
    assert transform_categories(sample, model)[band].fillna("<NA>").tolist() == expected


def test_reserved_category_names_do_not_collide(orders):
    orders["main_category"] = pd.Series([
        "Other", "Missing", "raw:Other", "raw:Missing", "actual", "actual", "Other", "Missing", None, "unseen",
    ], dtype="string")
    selected, model = fitted(orders)
    groups = transform_categories(selected, model)["main_category_group"]
    assert groups.iloc[:5].tolist() == ["raw:Other", "raw:Missing", "raw:raw:Other", "raw:raw:Missing", "actual"]
    assert groups.iloc[8:].tolist() == ["Missing", "Other"]


def test_missing_targets_are_not_imputed_as_satisfaction(orders):
    selected, model = fitted(orders)
    selected.loc[0, ["review_score", "delivery_days", "goods_value", "main_category", "customer_state"]] = pd.NA
    selected.loc[0, "order_purchase_timestamp"] = pd.NaT
    row = transform_categories(selected, model).iloc[0]
    assert pd.isna(row["review_score"]) and pd.isna(row["low_rating"])
    assert pd.isna(row["delivery_band"])
    assert pd.isna(row["cohort"])
    assert row["goods_value_band"] == row["main_category_group"] == row["customer_state"] == "Missing"


def test_transform_preserves_frozen_model_and_input(orders, tmp_path):
    selected, model = fitted(orders)
    before, before_model = selected.copy(deep=True), deepcopy(model)
    write_json(tmp_path / "categories.json", model)
    restored = read_json(tmp_path / "categories.json")
    expected = transform_categories(selected, model)
    pd.testing.assert_frame_equal(expected, transform_categories(selected, restored))
    pd.testing.assert_frame_equal(selected, before)
    assert model == before_model


def test_numeric_category_names_survive_csv_roundtrip(orders, tmp_path):
    result = prepare_features(orders)
    path = tmp_path / "categorized.csv"
    result.categorized.to_csv(path, index=False)
    loaded = read_categorized_csv(path)
    for column in CATEGORY_COLUMNS:
        pd.testing.assert_series_equal(loaded[column], result.categorized[column], check_names=False)
    assert loaded.loc[0, "review_score"] == "2"
    assert loaded.loc[0, "item_count_band"] == "2"


def test_sqlite_views_match_exported_population_categories(dataset):
    prepare_dataset(dataset)
    metadata = read_json(dataset / "outputs/categories.json")
    assert metadata["population_sizes"] == {"P_delivery": 1, "P_review": 1, "P_review_after_delivery": 1}
    with sqlite3.connect(dataset / "data/olist.sqlite") as connection:
        for name in ("P_delivery", "P_review", "P_review_after_delivery"):
            sql = pd.read_sql_query(f"SELECT * FROM {name} ORDER BY order_id", connection)
            csv = read_categorized_csv(dataset / f"data/processed/{name}.csv").sort_values("order_id").reset_index(drop=True)
            assert sql.order_id.tolist() == csv.order_id.tolist()
            for column in CATEGORY_COLUMNS:
                pd.testing.assert_series_equal(sql[column].astype("string"), csv[column], check_names=False)


def test_price_cut_boundaries_are_right_closed(orders):
    selected, model = fitted(orders)
    selected.loc[:5, "goods_value"] = [0, 27.5, np.nextafter(27.5, 100), 45, 62.5, np.nextafter(62.5, 100)]
    assert transform_categories(selected, model).loc[:5, "goods_value_band"].tolist() == [
        "price_1", "price_1", "price_2", "price_2", "price_3", "price_4",
    ]


def test_split_fraction_avoids_float_rounding_at_integer_count(orders):
    expanded = pd.concat([orders] * 5, ignore_index=True)
    expanded["order_id"] = pd.Series([f"o{i}" for i in range(50)], dtype="string")
    expanded["order_purchase_timestamp"] = pd.date_range("2018-01-01", periods=50)
    expanded["order_delivered_customer_date"] = expanded["order_purchase_timestamp"] + pd.Timedelta(5 * DAY_NS, unit="ns")
    expanded["order_estimated_delivery_date"] = expanded["order_purchase_timestamp"] + pd.Timedelta(7 * DAY_NS, unit="ns")
    expanded["review_answer_timestamp"] = expanded["order_purchase_timestamp"] + pd.Timedelta(6 * DAY_NS, unit="ns")
    selected, _ = select_populations(expanded)
    model = fit_categories(selected, fraction=0.14)
    assert model["cutoff"] == "2018-01-07"
    assert model["counts"]["P_delivery"]["discovery"] == 7


@pytest.mark.parametrize("score", [9, 1.5])
def test_invalid_target_score_cannot_enter_review_population(orders, score):
    orders["review_score"] = orders["review_score"].astype("Float64")
    orders.loc[0, "review_score"] = score
    result = prepare_features(orders)
    assert not result.analytical.loc[0, "review_eligible"]
    assert not result.analytical.loc[0, "review_after_delivery_eligible"]
    assert pd.isna(result.categorized.loc[0, "review_score"])
    assert pd.isna(result.categorized.loc[0, "low_rating"])


@pytest.mark.parametrize("offset_ns,timing,strict", [
    (-10**9, "before_delivery", False),
    (0, "at_or_after_delivery", True),
    (10**9, "at_or_after_delivery", True),
    (None, "Missing", False),
])
def test_review_timing_does_not_exclude_valid_rating_from_main_population(orders, offset_ns, timing, strict):
    delivered_at = orders.loc[0, "order_delivered_customer_date"]
    orders.loc[0, "review_answer_timestamp"] = (
        pd.NaT if offset_ns is None else delivered_at + pd.Timedelta(offset_ns, unit="ns")
    )
    result = prepare_features(orders)
    row = result.analytical.iloc[0]
    assert row["review_eligible"]
    assert bool(row["review_after_delivery_eligible"]) == strict
    assert row["review_timing"] == timing
    assert result.categorized.loc[0, "review_timing"] == timing
    assert row["order_id"] in set(result.populations["P_review"].order_id)
    assert (row["order_id"] in set(result.populations["P_review_after_delivery"].order_id)) == strict


def test_low_and_high_pre_delivery_scores_are_both_retained(orders):
    orders.loc[:1, "review_score"] = [1, 5]
    orders.loc[:1, "review_answer_timestamp"] = orders.loc[:1, "order_delivered_customer_date"] - pd.Timedelta(10**9, unit="ns")
    result = prepare_features(orders)
    assert result.analytical.loc[:1, "review_eligible"].all()
    assert not result.analytical.loc[:1, "review_after_delivery_eligible"].any()
    assert result.categorized.loc[:1, "low_rating"].tolist() == ["ano", "ne"]


def test_supplementary_empty_control_does_not_disable_main_control(orders):
    orders.loc[8:, "review_answer_timestamp"] = orders.loc[8:, "order_delivered_customer_date"] - pd.Timedelta(10**9, unit="ns")
    result = prepare_features(orders)
    assert result.categories["counts"]["P_review"] == {"discovery": 8, "control": 2}
    assert result.categories["counts"]["P_review_after_delivery"] == {"discovery": 8, "control": 0}
    assert result.categories["stability_available"]
    assert not result.categories["stability_by_population"]["P_review_after_delivery"]
    assert "P_review_after_delivery" in result.categories["control_unavailable_reasons"]


def test_changing_review_timing_preserves_delivery_fitted_parameters(orders):
    original = prepare_features(orders)
    orders["review_answer_timestamp"] = orders["order_delivered_customer_date"] - pd.Timedelta(10**9, unit="ns")
    changed = prepare_features(orders)
    for key in ("cutoff", "fraction_requested", "price_cuts", "price_quantiles", "top_categories", "intervals", "fit_rows"):
        assert changed.categories[key] == original.categories[key]
    assert changed.analytical["review_eligible"].all()
    assert not changed.analytical["review_after_delivery_eligible"].any()
