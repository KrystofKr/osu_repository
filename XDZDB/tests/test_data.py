import sqlite3
import pandas as pd
import pytest
from olist.source import read_json
from olist.prepare import RELATIONS, SCHEMAS, load_dataset, read_text_csv, validate_tables
from olist.source import SOURCE_FILES
from copy import deepcopy
from olist.prepare import DATA_ATTRIBUTES, QUALITY_FLAGS, build_analytical, parse_centavos
from olist.prepare import validate_tables
import numpy as np
from olist.prepare import build_analytical
from olist.categories import CATEGORY_COLUMNS, fit_categories, prepare_features, read_categorized_csv, select_populations, transform_categories
from olist.source import read_json, write_json


def test_valid_keys_relations_and_distinct_customer_identity(raw_tables):
    data = validate_tables(raw_tables)
    assert data.tables["customers"]["customer_unique_id"].nunique() == 1
    assert len(data.tables["customers"]) == 2
    assert data.tables["order_reviews"]["review_row_id"].tolist() == [1, 2]
    assert data.audit["sources"]["order_reviews"]["duplicate_review_ids"] == 1
    assert len(data.audit["relations"]) == 6
    assert all(relation["unmatched"] == 0 for relation in data.audit["relations"])
    assert data.audit["relations"][1]["max_children"] == 2
    assert data.audit["relations"][1]["parents_without_children"] == 1


def test_exact_duplicates_removed_only_from_working_tables(raw_tables):
    raw_tables["order_items"] = pd.concat([raw_tables["order_items"], raw_tables["order_items"].iloc[[0]]])
    data = validate_tables(raw_tables)
    assert len(data.raw_tables["order_items"]) == 3
    assert len(data.tables["order_items"]) == 2
    assert data.audit["sources"]["order_items"]["exact_duplicates"] == 1
    assert data.raw_tables["order_items"].iloc[0]["order_item_id"] == "01"
    assert data.tables["order_items"].iloc[0]["order_item_id"] == 1


def test_conflicting_primary_key_rejected(raw_tables):
    conflict = raw_tables["orders"].iloc[[0]].copy()
    conflict["order_status"] = "canceled"
    raw_tables["orders"] = pd.concat([raw_tables["orders"], conflict])
    with pytest.raises(ValueError, match="Konfliktní klíč orders"):
        validate_tables(raw_tables)


@pytest.mark.parametrize("name,key", [("order_items", "order_item_id"), ("order_payments", "payment_sequential")])
def test_normalized_sequence_key_collision_rejected(raw_tables, name, key):
    conflict = raw_tables[name].iloc[[0]].copy()
    conflict[key] = "0001"
    raw_tables[name] = pd.concat([raw_tables[name], conflict])
    with pytest.raises(ValueError, match=f"Konfliktní klíč {name}"):
        validate_tables(raw_tables)


@pytest.mark.parametrize("value", [None, "0", "-1", "1.5", "x", "9223372036854775808"])
def test_invalid_sequence_key_rejected(raw_tables, value):
    raw_tables["order_items"].loc[0, "order_item_id"] = value
    with pytest.raises(ValueError, match="Klíč order_items.order_item_id"):
        validate_tables(raw_tables)


@pytest.mark.parametrize("child,key,parent", RELATIONS)
@pytest.mark.parametrize("value", ["absent", None])
def test_invalid_foreign_key_rejected(raw_tables, child, key, parent, value):
    raw_tables[child].loc[0, key] = value
    with pytest.raises(ValueError, match=f"{child}.{key}"):
        validate_tables(raw_tables)


def test_missing_primary_key_rejected(raw_tables):
    raw_tables["customers"].loc[0, "customer_id"] = pd.NA
    with pytest.raises(ValueError, match="Chybí povinný klíč customers.customer_id"):
        validate_tables(raw_tables)


def test_schema_order_and_original_spelling_required(raw_tables):
    raw_tables["products"] = raw_tables["products"].rename(columns={"product_name_lenght": "product_name_length"})
    with pytest.raises(ValueError, match="Nesprávné schéma"):
        validate_tables(raw_tables)


def test_normalization_and_invalid_values_are_audited(raw_tables):
    raw_tables["orders"].loc[0, "order_approved_at"] = "2018-02-30 00:00:00"
    raw_tables["orders"].loc[1, "order_purchase_timestamp"] = "2018-01-01T12:00:00Z"
    raw_tables["customers"].loc[1, "customer_state"] = "XX"
    data = validate_tables(raw_tables)
    customers = data.tables["customers"]
    assert customers.loc[0, "customer_state"] == "SP"
    assert pd.isna(customers.loc[1, "customer_state"])
    assert customers["customer_zip_code_prefix"].tolist() == ["00123", "01234"]
    assert data.raw_tables["customers"].loc[0, "customer_state"] == " sp "
    stats = data.audit["sources"]["orders"]
    assert stats["invalid_values"]["order_approved_at"] == 1
    assert stats["invalid_values"]["order_purchase_timestamp"] == 1
    assert stats["missing"]["order_approved_at"] == 1
    assert pd.isna(data.tables["orders"].loc[0, "order_approved_at"])


def test_csv_preserves_literal_na_null_and_leading_zero(tmp_path):
    path = tmp_path / "values.csv"
    path.write_text("a,b,c,d\nNA,NULL,00123,\n", encoding="utf-8")
    table = read_text_csv(path, ("a", "b", "c", "d"))
    assert table.iloc[0, :3].tolist() == ["NA", "NULL", "00123"]
    assert pd.isna(table.iloc[0, 3])


def test_csv_accepts_utf8_bom_without_changing_column_names(tmp_path):
    path = tmp_path / "translation.csv"
    path.write_text("a,b\nx,y\n", encoding="utf-8-sig")
    assert read_text_csv(path, ("a", "b")).iloc[0].tolist() == ["x", "y"]


@pytest.mark.parametrize("text", [
    "a,a\nx,y\n", "b,a\nx,y\n", "a,b\nx\n", "a,b\nx,y,z\n",
    'a,b\n"unfinished,y\n', '"unfinished,b\n',
])
def test_malformed_csv_rejected(tmp_path, text):
    path = tmp_path / "wrong.csv"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        read_text_csv(path, ("a", "b"))


def build(tables):
    return build_analytical(validate_tables(tables))


def test_order_attributes_and_separate_aggregation(analytical_tables):
    source = analytical_tables
    multiplied = source["order_items"].merge(source["order_payments"], on="order_id")
    assert len(multiplied) == 4
    assert pd.to_numeric(multiplied["price"]).sum() == pytest.approx(2)
    result = build(source)
    row = result.orders.set_index("order_id").loc["o1"]
    expected = {
        "order_status": "delivered", "purchase_year": 2018, "purchase_month": 1,
        "purchase_weekday": 0, "customer_state": "SP", "approval_hours": 1,
        "dispatch_days": 1, "delivery_days": 4, "promised_days": 5, "delay_days": -1,
        "item_count": 2, "product_count": 2, "seller_count": 2, "category_count": 2,
        "goods_value": 1, "freight_value": 0.3, "freight_ratio": 0.3, "mean_item_price": 0.5,
        "max_item_price": 0.71, "main_category": "beta", "main_category_share": 0.71,
        "total_weight_g": 300, "mean_item_volume_cm3": 15, "mean_product_photos": 3,
        "cross_state_item_share": 0.5, "payment_value": 1.3, "payment_record_count": 2,
        "main_payment_type": "voucher", "max_installments": 2, "payment_type_count": 2,
        "review_score": 2, "low_rating": "ano", "review_lag_days": 1,
    }
    assert set(expected) == set(DATA_ATTRIBUTES)
    for name, value in expected.items():
        if isinstance(value, str):
            assert row[name] == value, name
        else:
            assert row[name] == pytest.approx(value), name
    assert len(result.orders) == 2
    assert result.orders["order_id"].is_unique
    assert not row[list(QUALITY_FLAGS)].any()
    assert row["goods_value_cents"] == 100
    assert row["freight_value_cents"] == 30
    assert row["payment_value_cents"] == 130
    assert result.audit["financial_reconciliation"]["price_cents"]["difference"] == 0
    assert result.audit["zero_installments"] == 1


def test_missing_child_rows_stay_unknown(analytical_tables):
    row = build(analytical_tables).orders.set_index("order_id").loc["o2"]
    assert row["no_items"] and row["no_payment"] and row["no_selected_review"]
    assert row["payment_record_count"] == 0
    assert pd.isna(row["payment_value"])
    assert pd.isna(row["goods_value"])
    assert pd.isna(row["low_rating"])
    assert not row["unknown_payment_value"]


@pytest.mark.parametrize("text,expected", [("0.29", 29), ("1.230", 123), ("-0.01", -1), (None, None)])
def test_money_is_exact(text, expected):
    assert parse_centavos(text) == expected


@pytest.mark.parametrize("text", ["1.001", "NaN", "Infinity", "abc", "1e100"])
def test_invalid_money_rejected(text):
    with pytest.raises(ValueError, match="peněžní částka"):
        parse_centavos(text)


@pytest.mark.parametrize("column", ["price", "freight_value"])
def test_negative_item_quarantines_entire_order(analytical_tables, column):
    analytical_tables["order_items"].loc[0, column] = "-0.01"
    result = build(analytical_tables)
    assert result.orders["order_id"].tolist() == ["o2"]
    assert result.audit["quarantine"]["order_ids"] == ["o1"]
    assert result.audit["quarantine"]["orders"] == 1
    assert result.audit["financial_reconciliation"]["price_cents"]["before"] == 0


@pytest.mark.parametrize("table,column,attributes", [
    ("order_items", "price", ("goods_value", "mean_item_price", "max_item_price", "main_category")),
    ("order_items", "freight_value", ("freight_value", "freight_ratio")),
    ("products", "product_category_name", ("category_count", "main_category", "main_category_share")),
    ("products", "product_weight_g", ("total_weight_g",)),
    ("products", "product_length_cm", ("mean_item_volume_cm3",)),
    ("products", "product_photos_qty", ("mean_product_photos",)),
    ("sellers", "seller_state", ("cross_state_item_share",)),
    ("order_payments", "payment_value", ("payment_value", "main_payment_type")),
    ("order_payments", "payment_type", ("main_payment_type", "payment_type_count")),
    ("order_payments", "payment_installments", ("max_installments",)),
])
def test_incomplete_inputs_do_not_become_partial_totals(analytical_tables, table, column, attributes):
    analytical_tables[table].loc[0, column] = pd.NA
    result = build(analytical_tables)
    row = result.orders.set_index("order_id").loc["o1"]
    for attribute in attributes:
        assert pd.isna(row[attribute]), attribute
    if column == "price":
        assert row["incomplete_item_prices"]
        assert result.audit["financial_reconciliation"]["price_cents"]["known_in_incomplete_orders"] == 71


def test_invalid_products_and_negative_payments_are_audited(analytical_tables):
    analytical_tables["products"].loc[0, "product_weight_g"] = "0"
    analytical_tables["products"].loc[0, "product_photos_qty"] = "1.5"
    analytical_tables["order_payments"].loc[0, "payment_value"] = "-0.01"
    row_result = build(analytical_tables)
    row = row_result.orders.set_index("order_id").loc["o1"]
    assert pd.isna(row["total_weight_g"]) and pd.isna(row["mean_product_photos"])
    assert pd.isna(row["payment_value"]) and row["unknown_payment_value"]
    assert row_result.audit["invalid_products"]["product_weight_g"] == 1
    assert row_result.audit["invalid_products"]["product_photos_qty"] == 1
    assert row_result.audit["negative_payment_rows"] == 1


def test_zero_photos_and_installments_remain_valid(analytical_tables):
    analytical_tables["products"]["product_photos_qty"] = "0"
    analytical_tables["order_payments"]["payment_installments"] = "0"
    result = build(analytical_tables)
    row = result.orders.set_index("order_id").loc["o1"]
    assert row["mean_product_photos"] == 0
    assert row["max_installments"] == 0
    assert result.audit["invalid_installments"] == 0


def test_main_category_and_payment_ties_use_original_code(analytical_tables):
    analytical_tables["order_items"]["price"] = "0.50"
    analytical_tables["order_payments"]["payment_value"] = "0.65"
    row = build(analytical_tables).orders.set_index("order_id").loc["o1"]
    assert row["main_category"] == "alpha"
    assert row["main_category_share"] == 0.5
    assert row["main_payment_type"] == "credit_card"


@pytest.mark.parametrize("last_score,last_answer", [
    ("9", "2018-01-07 10:00:00"), ("1", "2018-01-05 09:00:00"),
])
def test_review_selected_before_score_or_delivery_checks(analytical_tables, last_score, last_answer):
    # Druhý případ má obě odpovědi před doručením. Poslední se nesmí nahradit jinou.
    analytical_tables["order_reviews"].loc[0, "review_answer_timestamp"] = "2018-01-04 10:00:00"
    last = analytical_tables["order_reviews"].iloc[[0]].copy()
    last["review_id"] = "r2"
    last["review_score"] = last_score
    last["review_answer_timestamp"] = last_answer
    analytical_tables["order_reviews"] = pd.concat([analytical_tables["order_reviews"], last], ignore_index=True)
    result = build(analytical_tables)
    row = result.orders.set_index("order_id").loc["o1"]
    assert row["selected_review_id"] == "r2"
    if last_score == "9":
        assert pd.isna(row["review_score"]) and pd.isna(row["low_rating"])
        assert result.audit["invalid_selected_scores"] == 1
    else:
        assert row["review_score"] == 1 and row["low_rating"] == "ano"
        assert row["review_before_delivery"] and pd.isna(row["review_lag_days"])


def test_review_timestamp_ties_use_id_then_canonical_original_fields(analytical_tables):
    analytical_tables["order_reviews"].loc[0, "review_comment_message"] = "a"
    last = analytical_tables["order_reviews"].iloc[[0]].copy()
    last["review_comment_message"] = "z"
    last["review_score"] = "5"
    analytical_tables["order_reviews"] = pd.concat([last, analytical_tables["order_reviews"]], ignore_index=True)
    result = build(analytical_tables)
    row = result.orders.set_index("order_id").loc["o1"]
    assert row["review_score"] == 5
    assert result.audit["review_selection"]["conflicting_timestamp_rows"] == 2
    analytical_tables["order_reviews"].loc[1, "review_id"] = "z_id"
    assert build(analytical_tables).orders.set_index("order_id").loc["o1", "review_score"] == 2


def test_missing_review_time_is_not_selected(analytical_tables):
    last = analytical_tables["order_reviews"].iloc[[0]].copy()
    last["review_answer_timestamp"] = pd.NA
    last["review_score"] = "5"
    analytical_tables["order_reviews"] = pd.concat([
        analytical_tables["order_reviews"].astype("string"), last.astype("string"),
    ], ignore_index=True)
    assert build(analytical_tables).orders.set_index("order_id").loc["o1", "review_score"] == 2


def test_calendar_days_and_same_day_promise(analytical_tables):
    analytical_tables["orders"].loc[0, "order_estimated_delivery_date"] = "2018-01-01 00:00:00"
    analytical_tables["orders"].loc[0, "order_delivered_carrier_date"] = "2018-01-01 11:00:00"
    analytical_tables["orders"].loc[0, "order_delivered_customer_date"] = "2018-01-02 01:00:00"
    row = build(analytical_tables).orders.set_index("order_id").loc["o1"]
    assert row["promised_days"] == 0
    assert row["delivery_days"] == 1
    assert row["delay_days"] == 1
    assert pd.isna(row["dispatch_days"]) and row["carrier_before_purchase"]


@pytest.mark.parametrize("column,flag,attribute", [
    ("order_approved_at", "approval_before_purchase", "approval_hours"),
    ("order_delivered_carrier_date", "carrier_before_purchase", "dispatch_days"),
    ("order_delivered_customer_date", "delivery_before_purchase", "delivery_days"),
])
def test_negative_intervals_are_unknown_and_flagged(analytical_tables, column, flag, attribute):
    analytical_tables["orders"].loc[0, column] = "2017-12-31 23:59:59"
    row = build(analytical_tables).orders.set_index("order_id").loc["o1"]
    assert row[flag] and pd.isna(row[attribute])


def test_review_at_exact_delivery_time_is_valid(analytical_tables):
    analytical_tables["order_reviews"].loc[0, "review_answer_timestamp"] = "2018-01-05 10:00:00"
    row = build(analytical_tables).orders.set_index("order_id").loc["o1"]
    assert row["review_lag_days"] == 0 and not row["review_before_delivery"]


@pytest.mark.parametrize("amount,mismatch", [("0.71", False), ("0.72", True)])
def test_payment_mismatch_requires_more_than_one_centavo(analytical_tables, amount, mismatch):
    analytical_tables["order_payments"].loc[1, "payment_value"] = amount
    row = build(analytical_tables).orders.set_index("order_id").loc["o1"]
    assert bool(row["payment_mismatch"]) == mismatch


def test_aggregation_preserves_input_and_is_independent_of_item_order(analytical_tables):
    data = validate_tables(analytical_tables)
    original = deepcopy(data)
    result = build_analytical(data)
    for name in data.tables:
        pd.testing.assert_frame_equal(data.tables[name], original.tables[name])
    assert data.audit == original.audit
    analytical_tables["order_items"] = analytical_tables["order_items"].iloc[::-1]
    pd.testing.assert_frame_equal(result.orders, build(analytical_tables).orders)


def test_no_child_records_produce_unknown_attributes(analytical_tables):
    for name in ("order_items", "order_payments", "order_reviews"):
        analytical_tables[name] = analytical_tables[name].iloc[:0]
    result = build(analytical_tables)
    assert len(result.orders) == 2
    assert result.orders["no_items"].all()
    assert result.orders["no_payment"].all()
    assert result.orders["no_selected_review"].all()


def test_all_orders_quarantined_still_have_export_schema(analytical_tables):
    analytical_tables["orders"] = analytical_tables["orders"].iloc[[0]]
    analytical_tables["order_reviews"] = analytical_tables["order_reviews"].iloc[[0]]
    analytical_tables["order_items"].loc[0, "price"] = "-1"
    result = build(analytical_tables)
    assert result.orders.empty
    assert set(DATA_ATTRIBUTES) <= set(result.orders.columns)


@pytest.mark.parametrize("value", ["1.0000000000000000001", "Infinity", "-1", "9223372036854775808"])
def test_product_integer_validation_is_exact(analytical_tables, value):
    analytical_tables["products"].loc[0, "product_photos_qty"] = value
    result = build(analytical_tables)
    assert result.audit["invalid_products"]["product_photos_qty"] == 1
    assert pd.isna(result.orders.set_index("order_id").loc["o1", "mean_product_photos"])


def test_review_score_does_not_round_to_an_integer(analytical_tables):
    analytical_tables["order_reviews"].loc[0, "review_score"] = "1.0000000000000000001"
    result = build(analytical_tables)
    assert result.audit["invalid_selected_scores"] == 1
    assert pd.isna(result.orders.set_index("order_id").loc["o1", "low_rating"])


def test_money_aggregation_rejects_integer_overflow(analytical_tables):
    analytical_tables["order_items"]["price"] = "92233720368547758.07"
    with pytest.raises(ValueError, match="Součet _price je mimo rozsah int64"):
        build(analytical_tables)


def test_nonfinite_derived_weight_is_unknown(analytical_tables):
    analytical_tables["products"]["product_weight_g"] = "1e308"
    result = build(analytical_tables)
    assert pd.isna(result.orders.set_index("order_id").loc["o1", "total_weight_g"])
    assert result.audit["view"]["missing_attributes"]["total_weight_g"] == 2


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


def test_database_keeps_original_text_and_views_share_the_single_export(dataset):
    from olist.prepare import load_dataset, write_raw_database
    data = load_dataset(dataset)
    analytical = build_analytical(data)
    result = prepare_features(analytical.orders)
    write_raw_database(data, dataset / "data/olist.sqlite", analytical=result.analytical,
                       categorized=result.categorized)
    result.categorized.to_csv(dataset / "data/orders.csv", index=False)
    exported = read_categorized_csv(dataset / "data/orders.csv")
    assert len(exported) == 2 and set(DATA_ATTRIBUTES) <= set(exported.columns)
    with sqlite3.connect(dataset / "data/olist.sqlite") as connection:
        assert connection.execute("SELECT order_item_id FROM raw_order_items LIMIT 1").fetchone()[0] == "01"
        assert connection.execute("SELECT COUNT(DISTINCT order_id) FROM orders_analytical").fetchone()[0] == 2
        for name, flag in (("P_delivery", "delivery_eligible"), ("P_review", "review_eligible"),
                           ("P_review_after_delivery", "review_after_delivery_eligible")):
            sql = pd.read_sql_query(f"SELECT * FROM {name} ORDER BY order_id", connection)
            expected = exported.loc[exported[flag]].sort_values("order_id").reset_index(drop=True)
            assert sql.order_id.tolist() == expected.order_id.tolist()
            for column in CATEGORY_COLUMNS:
                pd.testing.assert_series_equal(sql[column].astype("string"), expected[column], check_names=False)
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("INSERT INTO orders_analytical SELECT * FROM orders_analytical LIMIT 1")
