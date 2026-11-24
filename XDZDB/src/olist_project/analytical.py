"""Analytický pohled s jedním řádkem na přijatou objednávku."""

from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import pandas as pd

from .io import write_json
from .features import prepare_features
from .prepare import ImportedData, SCHEMAS, TIME_COLUMNS, load_dataset, write_raw_database
from .state import invalidate_active_run, project_lock


DATA_ATTRIBUTES = (
    "order_status", "purchase_year", "purchase_month", "purchase_weekday", "customer_state",
    "approval_hours", "dispatch_days", "delivery_days", "promised_days", "delay_days",
    "item_count", "product_count", "seller_count", "category_count", "goods_value",
    "freight_value", "freight_ratio", "mean_item_price", "max_item_price", "main_category",
    "main_category_share", "total_weight_g", "mean_item_volume_cm3", "mean_product_photos",
    "cross_state_item_share", "payment_value", "payment_record_count", "main_payment_type",
    "max_installments", "payment_type_count", "review_score", "low_rating", "review_lag_days",
)
QUALITY_FLAGS = (
    "no_items", "no_payment", "no_selected_review", "review_before_delivery",
    "approval_before_purchase", "carrier_before_purchase", "delivery_before_purchase",
    "carrier_before_approval", "delivery_before_carrier", "delivery_before_approval",
    "payment_mismatch", "incomplete_item_prices", "incomplete_item_freight", "unknown_payment_value",
)
MONEY_COLUMNS = ("goods_value_cents", "freight_value_cents", "payment_value_cents")
COUNT_COLUMNS = (
    "purchase_year", "purchase_month", "purchase_weekday", "dispatch_days", "delivery_days",
    "promised_days", "delay_days", "item_count", "product_count", "seller_count", "category_count",
    "payment_record_count", "max_installments", "payment_type_count", "review_score", "review_lag_days",
)


@dataclass
class AnalyticalData:
    orders: pd.DataFrame
    audit: dict


def parse_centavos(value) -> int | None:
    if pd.isna(value):
        return None
    try:
        amount = Decimal(str(value))
        if not amount.is_finite():
            raise ValueError("částka musí být konečná")
        with localcontext() as context:
            context.prec = max(28, len(amount.as_tuple().digits) + 3)
            cents = amount * 100
        if cents != cents.to_integral_value():
            raise ValueError("částka obsahuje necelé centavos")
        number = int(cents)
        if not -(2**63) <= number < 2**63:
            raise ValueError("částka je mimo rozsah int64")
        return number
    except (InvalidOperation, ValueError, OverflowError) as error:
        raise ValueError(f"Neplatná peněžní částka {value!r}: {error}") from error


def _money(values: pd.Series) -> pd.Series:
    return pd.Series([parse_centavos(value) for value in values], index=values.index, dtype="Int64")


def _numeric(values: pd.Series, *, integer=False, positive=False) -> tuple[pd.Series, int]:
    if integer:
        numbers = []
        for value in values:
            number = None
            if not pd.isna(value):
                try:
                    exact = Decimal(str(value))
                    if exact.is_finite() and exact == exact.to_integral_value():
                        if (1 if positive else 0) <= exact < 2**63:
                            number = int(exact)
                except InvalidOperation:
                    pass
            numbers.append(number)
        parsed = pd.Series(numbers, index=values.index, dtype="Int64")
        return parsed, int((values.notna() & parsed.isna()).sum())
    parsed = pd.to_numeric(values, errors="coerce").astype("Float64")
    valid = pd.Series(np.isfinite(parsed.to_numpy(dtype=float, na_value=np.nan)), index=values.index)
    valid &= (parsed > 0 if positive else parsed >= 0).fillna(False)
    invalid = int((values.notna() & ~valid).sum())
    result = parsed.where(valid)
    return result, invalid


def _complete(grouped, column: str, operation: str) -> pd.Series:
    values = grouped[column]
    complete = values.count().eq(grouped.size())
    if operation == "sum" and pd.api.types.is_integer_dtype(values.obj.dtype):
        # Python celá čísla neobalí přetečený finanční součet zpět do int64.
        exact = grouped.obj.assign(_exact=grouped.obj[column].astype(object))
        totals = exact.groupby("order_id", sort=True)["_exact"].sum(min_count=1).where(complete)
        if not totals.dropna().between(-(2**63), 2**63 - 1).all():
            raise ValueError(f"Součet {column} je mimo rozsah int64.")
        return totals.astype("Int64")
    result = getattr(values, operation)().where(complete)
    if pd.api.types.is_numeric_dtype(result.dtype):
        result = result.where(np.isfinite(result.to_numpy(dtype=float, na_value=np.nan)))
    return result


def _exact_sum(values: pd.Series) -> int:
    return sum(int(value) for value in values.dropna())


def _main_code(table: pd.DataFrame, code: str, amount: str) -> tuple[pd.Series, pd.Series]:
    grouped = table.groupby("order_id", sort=True)
    complete = grouped[code].count().eq(grouped.size()) & grouped[amount].count().eq(grouped.size())
    totals = table.groupby(["order_id", code], as_index=False, sort=True)[amount].sum()
    winners = totals.sort_values(
        ["order_id", amount, code], ascending=[True, False, True], kind="stable"
    ).drop_duplicates("order_id").set_index("order_id")
    return winners[code].reindex(complete.index).where(complete), winners[amount].reindex(complete.index).where(complete)


def _item_aggregates(data: ImportedData, audit: dict) -> tuple[pd.DataFrame, list[str]]:
    items = data.tables["order_items"].copy()
    items["_price"] = _money(items["price"])
    items["_freight"] = _money(items["freight_value"])
    bad = (items["_price"] < 0) | (items["_freight"] < 0)
    excluded = sorted(items.loc[bad.fillna(False), "order_id"].unique().tolist())
    quarantined = items[items["order_id"].isin(excluded)]
    audit["quarantine"] = {
        "orders": len(excluded), "order_ids": excluded,
        "price_cents": _exact_sum(quarantined["_price"]),
        "freight_value_cents": _exact_sum(quarantined["_freight"]),
        "reason": "negative_item_price_or_freight",
    }
    items = items[~items["order_id"].isin(excluded)].copy()
    products = data.tables["products"].copy()
    audit["invalid_products"] = {}
    for column in SCHEMAS["products"][2:]:
        integer = column in ("product_name_lenght", "product_description_lenght", "product_photos_qty")
        products[column], invalid = _numeric(products[column], integer=integer, positive=not integer)
        audit["invalid_products"][column] = invalid
    products["_volume"] = products["product_length_cm"] * products["product_height_cm"] * products["product_width_cm"]
    products["_volume"] = products["_volume"].where(np.isfinite(products["_volume"].to_numpy(dtype=float, na_value=np.nan)))
    items = items.merge(products, on="product_id", how="left", validate="many_to_one")
    items = items.merge(
        data.tables["sellers"][["seller_id", "seller_state"]],
        on="seller_id", how="left", validate="many_to_one",
    )
    locations = data.tables["orders"][["order_id", "customer_id"]].merge(
        data.tables["customers"][["customer_id", "customer_state"]],
        on="customer_id", how="left", validate="many_to_one",
    )
    items = items.merge(locations[["order_id", "customer_state"]], on="order_id", how="left", validate="many_to_one")
    items["_cross_state"] = (items["seller_state"] != items["customer_state"]).astype("Float64")
    grouped = items.groupby("order_id", sort=True)
    result = pd.DataFrame({"item_count": grouped.size().astype("Int64")})
    result["product_count"] = grouped["product_id"].nunique()
    result["seller_count"] = grouped["seller_id"].nunique()
    result["category_count"] = grouped["product_category_name"].nunique().where(
        grouped["product_category_name"].count().eq(grouped.size())
    )
    result["goods_value_cents"] = _complete(grouped, "_price", "sum")
    result["freight_value_cents"] = _complete(grouped, "_freight", "sum")
    result["goods_value"] = result["goods_value_cents"] / 100
    result["freight_value"] = result["freight_value_cents"] / 100
    positive_goods = result["goods_value"].where(result["goods_value"] > 0)
    result["freight_ratio"] = result["freight_value"] / positive_goods
    result["mean_item_price"] = result["goods_value"] / result["item_count"]
    result["max_item_price"] = _complete(grouped, "_price", "max") / 100
    result["main_category"], main_value = _main_code(items, "product_category_name", "_price")
    result["main_category_share"] = (main_value / 100) / positive_goods
    result["total_weight_g"] = _complete(grouped, "product_weight_g", "sum")
    result["mean_item_volume_cm3"] = _complete(grouped, "_volume", "mean")
    result["mean_product_photos"] = _complete(grouped, "product_photos_qty", "mean")
    result["cross_state_item_share"] = _complete(grouped, "_cross_state", "mean")
    result["incomplete_item_prices"] = grouped["_price"].count().lt(grouped.size())
    result["incomplete_item_freight"] = grouped["_freight"].count().lt(grouped.size())
    audit["financial_reconciliation"] = {}
    for raw_column, total_column, label in (
        ("_price", "goods_value_cents", "price_cents"),
        ("_freight", "freight_value_cents", "freight_value_cents"),
    ):
        complete_orders = result.index[result[total_column].notna()]
        complete_rows = items["order_id"].isin(complete_orders)
        before = _exact_sum(items.loc[complete_rows, raw_column])
        after = _exact_sum(result[total_column])
        if before != after:
            raise ValueError(f"Agregace změnila finanční součet {label}.")
        audit["financial_reconciliation"][label] = {
            "before": before, "after": after, "difference": after - before,
            "known_in_incomplete_orders": _exact_sum(items.loc[~complete_rows, raw_column]),
        }
    return result, excluded


def _payment_aggregates(data: ImportedData, audit: dict) -> pd.DataFrame:
    payments = data.tables["order_payments"].copy()
    values = _money(payments["payment_value"])
    negative = values.lt(0).fillna(False)
    audit["negative_payment_rows"] = int(negative.sum())
    payments["_value"] = values.mask(negative)
    payments["_installments"], audit["invalid_installments"] = _numeric(
        payments["payment_installments"], integer=True
    )
    audit["zero_installments"] = int(payments["_installments"].eq(0).sum())
    grouped = payments.groupby("order_id", sort=True)
    result = pd.DataFrame({"payment_record_count": grouped.size().astype("Int64")})
    result["payment_value_cents"] = _complete(grouped, "_value", "sum")
    result["payment_value"] = result["payment_value_cents"] / 100
    result["main_payment_type"], _ = _main_code(payments, "payment_type", "_value")
    result["max_installments"] = _complete(grouped, "_installments", "max")
    result["payment_type_count"] = grouped["payment_type"].nunique().where(
        grouped["payment_type"].count().eq(grouped.size())
    )
    result["unknown_payment_value"] = grouped["_value"].count().lt(grouped.size())
    return result


def _selected_reviews(data: ImportedData, audit: dict) -> pd.DataFrame:
    reviews = data.tables["order_reviews"].copy()
    raw = data.raw_tables["order_reviews"]
    canonical = {
        index: json.dumps(
            {column: None if pd.isna(value) else str(value) for column, value in zip(raw.columns, row)},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        )
        for index, row in enumerate(raw.itertuples(index=False, name=None), start=1)
    }
    audit["review_selection"] = {
        "missing_answer_time": int(reviews["review_answer_timestamp"].isna().sum()),
        "conflicting_timestamp_rows": int(reviews.loc[reviews["review_answer_timestamp"].notna()].duplicated(
            ["order_id", "review_answer_timestamp"], keep=False
        ).sum()),
    }
    reviews["_canonical"] = reviews["review_row_id"].map(canonical)
    reviews["_review_id"] = reviews["review_id"].fillna("")
    selected = reviews[reviews["review_answer_timestamp"].notna()].sort_values(
        ["review_answer_timestamp", "_review_id", "_canonical"], kind="stable"
    ).drop_duplicates("order_id", keep="last").copy()
    score, _ = _numeric(selected["review_score"], integer=True, positive=True)
    invalid = score.isna() | ~score.between(1, 5)
    audit["invalid_selected_scores"] = int((selected["review_score"].notna() & invalid).sum())
    selected["review_score"] = score.mask(invalid)
    selected = selected.rename(columns={"review_row_id": "selected_review_row_id", "review_id": "selected_review_id"})
    return selected.set_index("order_id")[[
        "selected_review_row_id", "selected_review_id", "review_score", "review_answer_timestamp",
    ]]


def _calendar_days(end: pd.Series, start: pd.Series, *, signed=False, calendar_only=False) -> pd.Series:
    result = (end.dt.normalize() - start.dt.normalize()).dt.days.astype("Int64")
    if not signed:
        valid = result.ge(0) if calendar_only else end.ge(start)
        result = result.where(valid)
    return result


def build_analytical(data: ImportedData) -> AnalyticalData:
    audit = deepcopy(data.audit)
    audit["scope"] = "orders_analytical"
    items, excluded = _item_aggregates(data, audit)
    payments = _payment_aggregates(data, audit)
    reviews = _selected_reviews(data, audit)
    orders = data.tables["orders"].copy()
    orders = orders[~orders["order_id"].isin(excluded)]
    orders = orders.merge(
        data.tables["customers"][["customer_id", "customer_unique_id", "customer_state"]],
        on="customer_id", how="left", validate="many_to_one",
    ).set_index("order_id")
    for aggregated in (items, payments, reviews):
        orders = orders.join(aggregated, how="left", validate="one_to_one")
    orders["order_status"] = orders["order_status"].str.strip()
    purchase = orders["order_purchase_timestamp"]
    approval = orders["order_approved_at"]
    carrier = orders["order_delivered_carrier_date"]
    delivery = orders["order_delivered_customer_date"]
    promise = orders["order_estimated_delivery_date"]
    answer = orders["review_answer_timestamp"]
    orders["purchase_year"] = purchase.dt.year
    orders["purchase_month"] = purchase.dt.month
    orders["purchase_weekday"] = purchase.dt.dayofweek
    hours = (approval - purchase).dt.total_seconds() / 3600
    orders["approval_hours"] = hours.where(hours.ge(0))
    orders["dispatch_days"] = _calendar_days(carrier, purchase)
    orders["delivery_days"] = _calendar_days(delivery, purchase)
    orders["promised_days"] = _calendar_days(promise, purchase, calendar_only=True)
    orders["delay_days"] = _calendar_days(delivery, promise, signed=True)
    orders["review_lag_days"] = _calendar_days(answer, delivery)
    orders["low_rating"] = pd.Series(pd.NA, index=orders.index, dtype="string")
    orders.loc[orders["review_score"].between(1, 2).fillna(False), "low_rating"] = "ano"
    orders.loc[orders["review_score"].between(3, 5).fillna(False), "low_rating"] = "ne"

    orders["no_items"] = orders["item_count"].isna()
    orders["payment_record_count"] = orders["payment_record_count"].fillna(0)
    orders["no_payment"] = orders["payment_record_count"].eq(0)
    orders["no_selected_review"] = orders["selected_review_row_id"].isna()
    for flag, later, earlier in (
        ("review_before_delivery", answer, delivery),
        ("approval_before_purchase", approval, purchase),
        ("carrier_before_purchase", carrier, purchase),
        ("delivery_before_purchase", delivery, purchase),
        ("carrier_before_approval", carrier, approval),
        ("delivery_before_carrier", delivery, carrier),
        ("delivery_before_approval", delivery, approval),
    ):
        orders[flag] = later.lt(earlier)
    difference = (
        orders["payment_value_cents"].astype(object)
        - orders["goods_value_cents"].astype(object)
        - orders["freight_value_cents"].astype(object)
    )
    orders["payment_mismatch"] = difference.abs().gt(1).fillna(False)
    for column in QUALITY_FLAGS:
        orders[column] = orders[column].fillna(False).astype(bool)
    for column in (*COUNT_COLUMNS, *MONEY_COLUMNS, "selected_review_row_id"):
        orders[column] = orders[column].astype("Int64")
    for column in ("order_status", "customer_state", "main_category", "main_payment_type", "low_rating"):
        orders[column] = orders[column].astype("string")
    columns = [
        "order_id", "customer_id", "customer_unique_id", *DATA_ATTRIBUTES,
        *TIME_COLUMNS["orders"], "selected_review_row_id", "selected_review_id",
        "review_answer_timestamp", *MONEY_COLUMNS, *QUALITY_FLAGS,
    ]
    orders = orders.reset_index()[columns].sort_values("order_id").reset_index(drop=True)
    if orders["order_id"].isna().any() or not orders["order_id"].is_unique:
        raise ValueError("Analytický pohled musí mít právě jeden unikátní řádek na objednávku.")
    audit["quality_flags"] = {flag: int(orders[flag].sum()) for flag in QUALITY_FLAGS}
    audit["view"] = {
        "rows": len(orders), "data_attributes": len(DATA_ATTRIBUTES), "unique_order_id": True,
        "missing_attributes": {column: int(orders[column].isna().sum()) for column in DATA_ATTRIBUTES},
    }
    return AnalyticalData(orders, audit)


def prepare_dataset(root: Path, *, split_fraction: float = 0.8) -> AnalyticalData:
    with project_lock(root):
        return _prepare_dataset(root, split_fraction=split_fraction)


def _prepare_dataset(root: Path, *, split_fraction: float) -> AnalyticalData:
    data = load_dataset(root)
    result = build_analytical(data)
    features = prepare_features(result.orders, split_fraction)
    result.orders = features.analytical
    result.audit.update(features.audit)
    result.audit["scope"] = "orders_categorized"
    result.audit["view"].update(features.categories["population_sizes"])
    result.audit["view"]["categorized_columns"] = len(features.categorized.columns)
    processed = root / "data" / "processed"
    processed.mkdir(parents=True, exist_ok=True)
    frames = {"orders": result.orders, "orders_categorized": features.categorized, **features.populations}
    temporary = {}
    try:
        for name, frame in frames.items():
            with NamedTemporaryFile(dir=processed, suffix=".csv", delete=False) as stream:
                temporary[name] = Path(stream.name)
            frame.to_csv(temporary[name], index=False, date_format="%Y-%m-%d %H:%M:%S", float_format="%.17g")
        invalidate_active_run(root, "prepare")
        write_raw_database(
            data, root / "data" / "olist.sqlite", analytical=result.orders, categorized=features.categorized,
        )
        for name, path in temporary.items():
            path.replace(processed / f"{name}.csv")
        write_json(root / "outputs" / "categories.json", features.categories)
        write_json(root / "outputs" / "quality.json", result.audit)
    finally:
        for path in temporary.values():
            path.unlink(missing_ok=True)
    return result
