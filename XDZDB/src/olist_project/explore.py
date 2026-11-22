"""Souhrny průzkumných objednávek s explicitními jmenovateli."""

import pandas as pd

from .diagnostics import valid_review_scores


def select_discovery(orders: pd.DataFrame, selected_state: str | None = None) -> pd.DataFrame:
    selected = orders["cohort"].eq("discovery")
    if selected_state is not None:
        selected &= orders["customer_state"].eq(selected_state.strip().upper())
    return orders.loc[selected.fillna(False)].copy()


def rating_summary(orders: pd.DataFrame, column: str, levels: list[str]) -> pd.DataFrame:
    groups = orders[column].fillna("Missing")
    scores = valid_review_scores(orders)
    rows = []
    for level in levels:
        selected = groups.eq(level)
        rated = scores.loc[selected].dropna()
        low_n = int(rated.le(2).sum())
        rows.append({
            column: level, "orders_n": int(selected.sum()), "rated_n": len(rated),
            "low_n": low_n, "low_share": low_n / len(rated) if len(rated) else None,
        })
    return pd.DataFrame(rows, columns=[column, "orders_n", "rated_n", "low_n", "low_share"])


def delivery_summary(orders: pd.DataFrame, column: str, levels: list[str]) -> pd.DataFrame:
    groups = orders[column].fillna("Missing")
    days = pd.to_numeric(orders["delivery_days"], errors="coerce")
    rows = []
    for level in levels:
        selected = groups.eq(level)
        known = days.loc[selected].dropna()
        rows.append({
            column: level, "orders_n": int(selected.sum()), "delivery_known_n": len(known),
            "median_delivery_days": float(known.median()) if len(known) else None,
        })
    return pd.DataFrame(rows, columns=[column, "orders_n", "delivery_known_n", "median_delivery_days"])
