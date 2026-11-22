"""Popis dopadu výběru hodnocení po doručení."""

import pandas as pd

from .features import REVIEW_TIMING_LEVELS


def valid_review_scores(orders: pd.DataFrame) -> pd.Series:
    scores = pd.to_numeric(orders["review_score"], errors="coerce")
    return scores.where(scores.between(1, 5) & scores.mod(1).eq(0))


def _selection_counts(orders: pd.DataFrame) -> dict:
    retained = orders["review_after_delivery_eligible"].fillna(False).astype(bool)
    low = valid_review_scores(orders).le(2).fillna(False)
    before_n = len(orders)
    retained_n = int(retained.sum())
    excluded_n = before_n - retained_n
    low_before = int(low.sum())
    low_retained = int((low & retained).sum())
    low_excluded = low_before - low_retained
    return {
        "before_filter_n": before_n, "retained_n": retained_n, "excluded_n": excluded_n,
        "retained_fraction": retained_n / before_n if before_n else None,
        "low_n_before": low_before, "low_n_retained": low_retained, "low_n_excluded": low_excluded,
        "low_share_before": low_before / before_n if before_n else None,
        "low_share_retained": low_retained / retained_n if retained_n else None,
        "low_share_excluded": low_excluded / excluded_n if excluded_n else None,
    }


def review_filter_diagnostics(orders: pd.DataFrame, delay_levels: list[str]) -> dict:
    """Porovná hlavní P_review s doplňkovým výběrem hodnocení po doručení."""
    delivered = orders.loc[orders["delivery_eligible"].fillna(False)].copy()
    scored = delivered.loc[valid_review_scores(delivered).notna()].copy()
    main = scored.loc[scored["review_eligible"].fillna(False)].copy()
    main["delay_band"] = main["delay_band"].fillna("Missing")
    main["review_timing"] = main["review_timing"].fillna("Missing")
    if set(main["delay_band"]) - set(delay_levels):
        raise ValueError("Diagnostika narazila na nedeklarované pásmo zpoždění.")
    periods = {}
    for period in ("all", "discovery", "control"):
        population = main if period == "all" else main.loc[main["cohort"].eq(period)]
        delivery_period = delivered if period == "all" else delivered.loc[delivered["cohort"].eq(period)]
        scored_period = scored if period == "all" else scored.loc[scored["cohort"].eq(period)]
        periods[period] = {
            **_selection_counts(population),
            "delivery_n": len(delivery_period),
            "scored_delivery_n": len(scored_period),
            "without_valid_score_n": len(delivery_period) - len(scored_period),
            "without_valid_promise_n": len(scored_period) - len(population),
            "timing_counts": {level: int(population["review_timing"].eq(level).sum()) for level in REVIEW_TIMING_LEVELS},
            "rows": [
                {"delay_band": level, **_selection_counts(population.loc[population["delay_band"].eq(level)])}
                for level in delay_levels
            ],
        }
    return {"selection": {
        "base": "P_review: delivered orders with a valid selected score and promise, independent of answer timing",
        "comparison_population": "P_review_after_delivery",
        "excluded_meaning": "Outside the supplementary comparison; these orders remain in the main analysis",
        "purpose": "Post hoc descriptive selection diagnostic; no new hypotheses or threshold tuning",
        "periods": periods,
    }}
