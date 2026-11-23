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
