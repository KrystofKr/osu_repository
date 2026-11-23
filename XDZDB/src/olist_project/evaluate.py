"""Nezávislý přepočet četností a metrik nalezeného pravidla."""

from math import isclose, isfinite

import pandas as pd

from .miners.common import condition_mask


def fourfold_metrics(frame: pd.DataFrame, condition: dict[str, str], target: str, positive: str) -> dict:
    if frame[target].isna().any():
        raise ValueError("Čtyřpolní tabulka vyžaduje známé cílové hodnoty.")
    antecedent = condition_mask(frame, condition)
    consequent = frame[target].eq(positive)
    a = int((antecedent & consequent).sum())
    b = int((antecedent & ~consequent).sum())
    c = int((~antecedent & consequent).sum())
    d = int((~antecedent & ~consequent).sum())
    population_n = len(frame)
    segment_n = a + b
    confidence = a / segment_n if segment_n else None
    reference = (a + c) / population_n if population_n else None
    lift = confidence / reference if confidence is not None and reference else None
    return {
        "fourfold": [a, b, c, d], "population_n": population_n, "segment_n": segment_n,
        "base": a, "confidence": confidence, "support": a / population_n if population_n else None,
        "reference": reference, "lift": lift, "aad": lift - 1 if lift is not None else None,
    }


def verify_fourfold(metrics: dict, library_fourfold: list, library_quantifiers: dict,
                    thresholds: dict, epsilon: float) -> None:
    if list(library_fourfold) != metrics["fourfold"]:
        raise ValueError(f"Čtyřpolní tabulka nesouhlasí: CleverMiner {library_fourfold}, přepočet {metrics['fourfold']}.")
    expected = {"base": metrics["base"], "rel_base": metrics["support"],
                "conf": metrics["confidence"], "aad": metrics["aad"]}
    for key, value in expected.items():
        actual = library_quantifiers.get(key)
        if value is None or actual is None or not isfinite(float(actual)) or not isclose(float(actual), value, rel_tol=0, abs_tol=epsilon):
            raise ValueError(f"Metrika {key} nesouhlasí: CleverMiner {actual}, přepočet {value}.")
    if (metrics["base"] < thresholds["Base"] or metrics["confidence"] + epsilon < thresholds["conf"]
            or metrics["aad"] + epsilon < thresholds["aad"]):
        raise ValueError("Nalezené pravidlo nesplňuje zadané prahy.")


def histogram_metrics(frame: pd.DataFrame, condition: dict[str, str], target: str,
                      target_order: list[str], min_difference: float, epsilon: float) -> dict:
    if frame[target].isna().any() or not set(frame[target]).issubset(target_order):
        raise ValueError("Histogram vyžaduje známé hodnoty z deklarovaných cílových pásem.")
    subset = frame.loc[condition_mask(frame, condition), target].value_counts()
    global_counts = frame[target].value_counts()
    histogram = {category: int(subset.get(category, 0)) for category in target_order}
    reference_histogram = {category: int(global_counts.get(category, 0)) for category in target_order}
    segment_n, population_n = sum(histogram.values()), len(frame)
    shares = {category: count / segment_n if segment_n else None for category, count in histogram.items()}
    reference_shares = {category: count / population_n if population_n else None
                        for category, count in reference_histogram.items()}
    # Při shodě maxim vyhrává první pásmo v předem deklarovaném pořadí.
    dominant = max(target_order, key=histogram.get) if segment_n else None
    dominant_share = shares[dominant] if dominant is not None else None
    reference_share = reference_shares[dominant] if dominant is not None else None
    difference = dominant_share - reference_share if dominant is not None else None
    return {
        "population_n": population_n, "segment_n": segment_n, "base": segment_n,
        "support": segment_n / population_n if population_n else None,
        "histogram": histogram, "shares": shares,
        "reference_histogram": reference_histogram, "reference_shares": reference_shares,
        "dominant_band": dominant, "dominant_share": dominant_share, "reference_share": reference_share,
        "difference_pp": 100 * difference if difference is not None else None,
        "selected": difference is not None and difference + epsilon >= min_difference,
    }


def verify_histogram(metrics: dict, library_histogram: dict, library_quantifiers: dict,
                     thresholds: dict, epsilon: float) -> None:
    if library_histogram != metrics["histogram"]:
        raise ValueError("Histogram CleverMineru nesouhlasí s nezávislým přepočtem.")
    expected = {"base": metrics["base"], "rel_base": metrics["support"],
                "max": max(metrics["histogram"].values()), "rel_max": metrics["dominant_share"]}
    for key, value in expected.items():
        actual = library_quantifiers.get(key)
        if value is None or actual is None or not isfinite(float(actual)) or not isclose(float(actual), value, rel_tol=0, abs_tol=epsilon):
            raise ValueError(f"Metrika {key} histogramu nesouhlasí: CleverMiner {actual}, přepočet {value}.")
    if metrics["base"] < thresholds["Base"] or metrics["dominant_share"] + epsilon < thresholds["RelMax"]:
        raise ValueError("Nalezený histogram nesplňuje zadané prahy.")
