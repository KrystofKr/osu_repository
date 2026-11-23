"""Čtení kategorií a vyhodnocení již nalezených podmínek."""

from decimal import Decimal, InvalidOperation

import pandas as pd


def category_label(value, available: set[str]) -> str:
    label = str(value)
    if label in available:
        return label
    # API může textové číselné kategorie vrátit jako int nebo float.
    try:
        number = Decimal(label)
        matches = []
        for candidate in available:
            try:
                if Decimal(candidate) == number:
                    matches.append(candidate)
            except InvalidOperation:
                continue
    except InvalidOperation:
        matches = []
    if len(matches) != 1:
        raise ValueError(f"Kategorie {value!r} z CleverMineru nemá jednoznačný protějšek ve vstupu.")
    return matches[0]


def condition_mask(frame: pd.DataFrame, condition: dict[str, str]) -> pd.Series:
    mask = pd.Series(True, index=frame.index)
    for column, category in condition.items():
        mask &= frame[column].eq(category).fillna(False)
    return mask


def align_histogram(counts: list[int], library_order: list, target_order: list[str]) -> dict[str, int]:
    if len(counts) != len(library_order):
        raise ValueError("Histogram knihovny nemá stejný počet četností a názvů kategorií.")
    labels = [category_label(value, set(target_order)) for value in library_order]
    if len(labels) != len(set(labels)) or any(type(count) is not int or count < 0 for count in counts):
        raise ValueError("Histogram knihovny obsahuje opakované kategorie nebo neplatné četnosti.")
    mapped = dict(zip(labels, counts))
    return {category: mapped.get(category, 0) for category in target_order}
