"""Nezávislé metriky nalezených podmínek a jejich vyhodnocení na kontrole."""

from copy import deepcopy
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
                      target_order: list[str], min_difference: float, epsilon: float,
                      *, fixed_band: str | None = None) -> dict:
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
    if fixed_band is not None and fixed_band not in target_order:
        raise ValueError("Pevné pásmo kontroly nepatří do deklarovaného cíle.")
    dominant = fixed_band if fixed_band is not None else (max(target_order, key=histogram.get) if segment_n else None)
    dominant_share = shares[dominant] if dominant is not None else None
    reference_share = reference_shares[dominant] if dominant is not None else None
    difference = dominant_share - reference_share if dominant_share is not None and reference_share is not None else None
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


def evaluate_control(result: dict, frame: pd.DataFrame, task: dict, epsilon: float, *, kind: str) -> dict:
    """Vyhodnotí jen již nalezené podmínky; kategorie ani hypotézy se zde neučí."""
    if kind not in {"ft", "cf"}:
        raise ValueError("Neznámý typ kontrolní úlohy.")
    evaluated = deepcopy(result)
    unavailable = {"status": "unavailable", "reason": "Kontrolní populace neobsahuje žádné objednávky.",
                   "population_n": 0, "stable_thresholds": None, "thresholds_passed": None}
    for rule in evaluated["rules"]:
        condition = rule["condition"]
        if not 1 <= len(condition) <= task["max_length"] or not set(condition).issubset(task["attributes"]):
            raise ValueError("Kontrolní podmínka neodpovídá zmrazené úloze.")
        if kind == "ft" and rule["conclusion"] != {task["target"]["name"]: task["target"]["value"]}:
            raise ValueError("Kontrolní následek neodpovídá průzkumnému pravidlu.")
        if kind == "cf" and rule["dominant_band"] not in task["target_order"]:
            raise ValueError("Kontrolní pásmo neodpovídá průzkumnému nálezu.")
        if frame.empty:
            rule["control"] = dict(unavailable)
            continue
        if kind == "ft":
            target = task["target"]
            metrics = fourfold_metrics(frame, condition, target["name"], target["value"])
            thresholds = task["quantifiers"]
            checks = {"Base": metrics["base"] >= thresholds["Base"],
                      "conf": metrics["confidence"] is not None and metrics["confidence"] + epsilon >= thresholds["conf"],
                      "aad": metrics["aad"] is not None and metrics["aad"] + epsilon >= thresholds["aad"]}
        else:
            # Pásmo je hypotéza z discovery; nové maximum na kontrole se nevybírá.
            metrics = histogram_metrics(frame, condition, task["target"], task["target_order"],
                                        task["min_difference"], epsilon, fixed_band=rule["dominant_band"])
            thresholds = task["quantifiers"]
            checks = {"Base": metrics["base"] >= thresholds["Base"],
                      "RelMax": metrics["dominant_share"] is not None and metrics["dominant_share"] + epsilon >= thresholds["RelMax"],
                      "min_difference": metrics["selected"]}
        rule["control"] = {"status": "available", "reason": None, **metrics,
                           "thresholds_passed": checks, "stable_thresholds": all(checks.values())}
    evaluated["control"] = {
        "status": "available" if len(frame) else "unavailable",
        "reason": None if len(frame) else unavailable["reason"], "population_n": len(frame),
        "evaluated_rules": len(evaluated["rules"]) if len(frame) else 0,
        "stable_rules": sum(rule["control"]["stable_thresholds"] for rule in evaluated["rules"]) if len(frame) else None,
    }
    return evaluated
