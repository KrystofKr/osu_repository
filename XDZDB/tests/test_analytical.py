from copy import deepcopy
import sqlite3

import pandas as pd
import pytest

from olist_project.analytical import DATA_ATTRIBUTES, QUALITY_FLAGS, build_analytical, parse_centavos, prepare_dataset
from olist_project.prepare import validate_tables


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
    # Druhý případ má obě odpovědi před doručením; poslední se nesmí nahradit jinou.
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


def test_prepare_persists_both_raw_and_analytical_values(dataset):
    result = prepare_dataset(dataset)
    csv = pd.read_csv(dataset / "data/processed/orders.csv", dtype={"order_id": "string"})
    assert len(csv) == len(result.orders) == 2
    assert set(DATA_ATTRIBUTES) <= set(csv.columns)
    with sqlite3.connect(dataset / "data/olist.sqlite") as connection:
        assert connection.execute("SELECT order_item_id FROM raw_order_items LIMIT 1").fetchone()[0] == "01"
        assert connection.execute("SELECT COUNT(*) FROM orders_analytical").fetchone()[0] == 2
        assert connection.execute("SELECT COUNT(DISTINCT order_id) FROM orders_analytical").fetchone()[0] == 2
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute("INSERT INTO orders_analytical SELECT * FROM orders_analytical LIMIT 1")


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
