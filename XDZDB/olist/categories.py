"""Analytické populace, časové kohorty a zmrazená kategorizace."""

from dataclasses import dataclass
from decimal import Decimal
from math import ceil, isfinite
from pathlib import Path

import numpy as np
import pandas as pd

from .prepare import BRAZIL_STATES


CATEGORY_COLUMNS = (
    "delivery_band", "delay_band", "goods_value_band", "freight_ratio_band",
    "item_count_band", "seller_count_band", "installments_band", "cross_state_band",
    "main_category_group", "customer_state", "review_score", "low_rating", "review_timing",
)
POPULATION_FLAGS = {
    "P_delivery": "delivery_eligible",
    "P_review": "review_eligible",
    "P_review_after_delivery": "review_after_delivery_eligible",
}
REVIEW_TIMING_LEVELS = ("before_delivery", "at_or_after_delivery", "Missing")


@dataclass
class CategorizedData:
    analytical: pd.DataFrame
    categorized: pd.DataFrame
    populations: dict[str, pd.DataFrame]
    categories: dict
    audit: dict


def select_populations(orders: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    if orders["order_id"].isna().any() or not orders["order_id"].is_unique:
        raise ValueError("Populace vyžadují jeden unikátní řádek na objednávku.")
    result = orders.copy()
    total = len(result)

    def flow(initial, steps):
        mask = initial.copy()
        previous = total
        records = []
        for label, condition in steps:
            mask &= condition.fillna(False)
            remaining = int(mask.sum())
            records.append({"step": label, "remaining": remaining, "removed": previous - remaining})
            previous = remaining
        return mask, records

    all_rows = pd.Series(True, index=result.index)
    delivery, delivery_flow = flow(all_rows, [
        ("accepted_orders", all_rows),
        ("delivered_status", result["order_status"].eq("delivered")),
        ("valid_purchase_and_delivery", result["order_purchase_timestamp"].notna() & result["order_delivered_customer_date"].notna()),
        ("nonnegative_delivery", result["delivery_days"].ge(0) & result["order_delivered_customer_date"].ge(result["order_purchase_timestamp"])),
    ])
    review, review_flow = flow(delivery, [
        ("P_delivery", delivery),
        ("valid_score", result["review_score"].between(1, 5) & result["review_score"].mod(1).eq(0)),
        ("valid_nonnegative_promise", result["order_estimated_delivery_date"].notna() & result["promised_days"].ge(0)),
    ])
    after_delivery, after_delivery_flow = flow(review, [
        ("P_review", review),
        ("answer_at_or_after_delivery", result["review_answer_timestamp"].ge(result["order_delivered_customer_date"])),
    ])
    result["delivery_eligible"] = delivery.astype(bool)
    result["review_eligible"] = review.astype(bool)
    result["review_after_delivery_eligible"] = after_delivery.astype(bool)
    result["review_timing"] = pd.Series("Missing", index=result.index, dtype="string")
    answer, delivered_at = result["review_answer_timestamp"], result["order_delivered_customer_date"]
    result.loc[answer.lt(delivered_at).fillna(False), "review_timing"] = "before_delivery"
    result.loc[answer.ge(delivered_at).fillna(False), "review_timing"] = "at_or_after_delivery"
    return result, {
        "delivery_flow": delivery_flow, "review_flow": review_flow,
        "review_after_delivery_flow": after_delivery_flow,
        "review_timing": {"population": "P_review", "counts": {
            level: int((review & result["review_timing"].eq(level)).sum()) for level in REVIEW_TIMING_LEVELS
        }},
    }


def _escape_category(value: str) -> str:
    return "raw:" + value if value in ("Other", "Missing") or value.startswith("raw:") else value


def _cohorts(orders: pd.DataFrame, cutoff: str) -> pd.Series:
    dates = orders["order_purchase_timestamp"].dt.normalize()
    result = pd.Series(pd.NA, index=orders.index, dtype="string")
    result.loc[dates.le(pd.Timestamp(cutoff))] = "discovery"
    result.loc[dates.gt(pd.Timestamp(cutoff))] = "control"
    return result


def fit_categories(orders: pd.DataFrame, fraction: float = 0.8) -> dict:
    if not isfinite(fraction) or not 0 < fraction <= 1:
        raise ValueError("Podíl průzkumné části musí být v intervalu (0, 1].")
    delivery = orders.loc[orders["delivery_eligible"]]
    if delivery.empty:
        raise ValueError("Nelze naučit kategorie bez způsobilých doručených objednávek.")
    dates = delivery["order_purchase_timestamp"].dt.normalize()
    cumulative = dates.value_counts().sort_index().cumsum()
    target = ceil(Decimal(str(fraction)) * len(delivery))
    cutoff = cumulative.index[cumulative.ge(target)][0].date().isoformat()
    cohorts = _cohorts(orders, cutoff)
    discovery = orders.loc[orders["delivery_eligible"] & cohorts.eq("discovery").fillna(False)]
    prices = discovery["goods_value"].dropna()
    prices = prices.loc[np.isfinite(prices.to_numpy(dtype=float)) & prices.ge(0)]
    quantiles = prices.quantile([0.25, 0.5, 0.75], interpolation="linear").tolist() if len(prices) else []
    # Konstantní cena potřebuje jedno pásmo, jinak pouze odstraníme shodné hrany.
    cuts = sorted(set(float(value) for value in quantiles)) if prices.nunique() > 1 else []
    frequencies = discovery["main_category"].dropna().value_counts()
    top = sorted(frequencies.index, key=lambda code: (-int(frequencies[code]), str(code)))[:5]
    top = [str(code) for code in top]
    counts = {
        name: {
            cohort: int((orders[flag] & cohorts.eq(cohort).fillna(False)).sum())
            for cohort in ("discovery", "control")
        }
        for name, flag in POPULATION_FLAGS.items()
    }
    availability = {name: count["control"] > 0 for name, count in counts.items()}
    categories = {
        "delivery_band": ["0-7", "8-14", "15-21", "22+"],
        "delay_band": ["before", "on_time", "late_1_3", "late_4_7", "late_8_plus", "Missing"],
        "goods_value_band": [f"price_{i + 1}" for i in range(len(cuts) + 1)] + ["Missing"],
        "freight_ratio_band": ["0-10%", "10-20%", "20-30%", "30%+", "Missing"],
        "item_count_band": ["1", "2", "3+", "Missing"],
        "seller_count_band": ["1", "2+", "Missing"],
        "installments_band": ["0-1", "2-3", "4-6", "7+", "Missing"],
        "cross_state_band": ["none", "some", "all", "Missing"],
        "main_category_group": [_escape_category(code) for code in top] + ["Other", "Missing"],
        "customer_state": sorted(BRAZIL_STATES) + ["Missing"],
        "review_score": ["1", "2", "3", "4", "5"],
        "low_rating": ["ne", "ano"],
        "review_timing": list(REVIEW_TIMING_LEVELS),
    }
    return {
        "cutoff": cutoff, "fraction_requested": float(fraction),
        "price_cuts": cuts, "price_quantiles": [float(value) for value in quantiles],
        "top_categories": top, "categories": categories, "counts": counts,
        "population_sizes": {name: sum(count.values()) for name, count in counts.items()},
        "fit_population": "P_delivery.discovery", "fit_rows": len(discovery),
        "fit_price_rows": len(prices),
        "primary_populations": ["P_delivery", "P_review"],
        "stability_available": availability["P_delivery"] and availability["P_review"],
        "stability_by_population": availability,
        "population_definitions": {
            "P_delivery": "Delivered orders with valid purchase/delivery times and nonnegative delivery interval",
            "P_review": "P_delivery with valid selected score 1-5 and known nonnegative promise. Answer timing is not a filter",
            "P_review_after_delivery": "P_review with answer timestamp at or after delivery. Supplementary comparison",
        },
        "control_unavailable_reasons": {
            name: "Kontrolní populace je prázdná." for name, available in availability.items() if not available
        },
        "intervals": {
            "delivery_band": {"cuts": [7, 14, 21], "minimum": 0},
            "delay_band": {"cuts": [-1, 0, 3, 7]},
            "freight_ratio_band": {"cuts": [0.1, 0.2, 0.3], "minimum": 0},
            "item_count_band": {"cuts": [1, 2], "minimum": 1},
            "seller_count_band": {"cuts": [1], "minimum": 1},
            "installments_band": {"cuts": [1, 3, 6], "minimum": 0},
        },
    }


def _bands(values: pd.Series, cuts: list, labels: list, *, minimum=None, missing=True) -> pd.Series:
    known = values.notna() & pd.Series(np.isfinite(values.to_numpy(dtype=float, na_value=np.nan)), index=values.index)
    if minimum is not None:
        known &= values.ge(minimum).fillna(False)
    categorized = pd.cut(values.where(known), [-np.inf, *cuts, np.inf], labels=labels, right=True)
    result = categorized.astype("string")
    return result.fillna("Missing") if missing else result


def transform_categories(orders: pd.DataFrame, fitted: dict) -> pd.DataFrame:
    result = orders.copy()
    result["cohort"] = _cohorts(result, fitted["cutoff"])
    columns = {
        "delivery_band": "delivery_days", "delay_band": "delay_days",
        "freight_ratio_band": "freight_ratio", "item_count_band": "item_count",
        "seller_count_band": "seller_count", "installments_band": "max_installments",
    }
    for band, column in columns.items():
        definition = fitted["intervals"][band]
        labels = [label for label in fitted["categories"][band] if label != "Missing"]
        result[band] = _bands(
            result[column], definition["cuts"], labels,
            minimum=definition.get("minimum"), missing=band != "delivery_band",
        )
    price_labels = [label for label in fitted["categories"]["goods_value_band"] if label != "Missing"]
    result["goods_value_band"] = _bands(result["goods_value"], fitted["price_cuts"], price_labels, minimum=0)
    cross = result["cross_state_item_share"]
    result["cross_state_band"] = pd.Series("Missing", index=result.index, dtype="string")
    result.loc[cross.eq(0).fillna(False), "cross_state_band"] = "none"
    result.loc[(cross.gt(0) & cross.lt(1)).fillna(False), "cross_state_band"] = "some"
    result.loc[cross.eq(1).fillna(False), "cross_state_band"] = "all"
    main = result["main_category"]
    result["main_category_group"] = pd.Series("Other", index=result.index, dtype="string")
    selected = main.isin(fitted["top_categories"])
    result.loc[selected, "main_category_group"] = main.loc[selected].map(_escape_category)
    result.loc[main.isna(), "main_category_group"] = "Missing"
    result["customer_state"] = result["customer_state"].astype("string").fillna("Missing")
    scores = result["review_score"]
    valid_scores = scores.between(1, 5) & scores.mod(1).eq(0)
    result["review_score"] = scores.where(valid_scores).astype("Int64").astype("string")
    result["low_rating"] = result["review_score"].map({"1": "ano", "2": "ano", "3": "ne", "4": "ne", "5": "ne"}).astype("string")
    for column in CATEGORY_COLUMNS:
        result[column] = result[column].astype("string")
    return result


def prepare_features(orders: pd.DataFrame, fraction: float = 0.8) -> CategorizedData:
    analytical, audit = select_populations(orders)
    fitted = fit_categories(analytical, fraction)
    categorized = transform_categories(analytical, fitted)
    populations = {
        name: categorized.loc[categorized[flag]].copy() for name, flag in POPULATION_FLAGS.items()
    }
    audit["population_sizes"] = fitted["population_sizes"]
    audit["population_definitions"] = fitted["population_definitions"]
    audit["time_split"] = {
        key: fitted[key] for key in ("cutoff", "fraction_requested", "counts", "stability_available", "stability_by_population")
    }
    return CategorizedData(analytical, categorized, populations, fitted, audit)


def read_categorized_csv(path: Path) -> pd.DataFrame:
    # Číselné názvy kategorií musí zůstat textem i při načtení bez notebooku.
    dtypes = {column: "string" for column in (*CATEGORY_COLUMNS, "order_id", "customer_id", "customer_unique_id", "cohort")}
    return pd.read_csv(path, dtype=dtypes, keep_default_na=False, na_values=[""])
