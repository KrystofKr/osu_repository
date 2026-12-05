"""Spustí 4ft-Miner a CF-Miner přes Python API CleverMineru.

Notebook předá kategorizované P_review nebo P_delivery z categories.py.
CleverMiner hledá podmínky. Tento modul u nalezených podmínek přepočítá
četnosti a metriky z objednávek a porovná je s API. Modul plots.py vybírá ukázky,
report.py ukládá úplné nálezy a chystá výstupy pro zprávu.
"""

from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal, InvalidOperation
from importlib.metadata import version
import json
from math import isclose, isfinite
from pathlib import Path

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
    """Vybere řádky splňující všechny rovnosti, třeba customer_state=RJ a seller_count_band=1."""
    mask = pd.Series(True, index=frame.index)
    for column, category in condition.items():
        mask &= frame[column].eq(category).fillna(False)
    return mask


def align_histogram(counts: list[int], library_order: list, target_order: list[str]) -> dict[str, int]:
    """Spáruje četnosti s názvy pásem a doplní nuly u nepozorovaných pásem."""
    if len(counts) != len(library_order):
        raise ValueError("Histogram knihovny nemá stejný počet četností a názvů kategorií.")
    labels = [category_label(value, set(target_order)) for value in library_order]
    if len(labels) != len(set(labels)) or any(type(count) is not int or count < 0 for count in counts):
        raise ValueError("Histogram knihovny obsahuje opakované kategorie nebo neplatné četnosti.")
    mapped = dict(zip(labels, counts))
    return {category: mapped.get(category, 0) for category in target_order}


def fourfold_metrics(frame: pd.DataFrame, condition: dict[str, str], target: str, positive: str) -> dict:
    """Přepočítá čtyřpolní tabulku a kvantifikátory jedné nalezené podmínky."""
    if frame[target].isna().any():
        raise ValueError("Čtyřpolní tabulka vyžaduje známé cílové hodnoty.")
    antecedent = condition_mask(frame, condition)
    consequent = frame[target].eq(positive)
    # Uvnitř skupiny počítáme a, b. Mimo skupinu c, d. Kladný cíl mají a, c.
    a = int((antecedent & consequent).sum())
    b = int((antecedent & ~consequent).sum())
    c = int((~antecedent & consequent).sum())
    d = int((~antecedent & ~consequent).sum())
    population_n = len(frame)
    segment_n = a + b
    # FT Base je a. Confidence používá skupinu, support a reference celou populaci.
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
    """Ověří shodu s API a prahy. CleverMiner zapisuje lift minus jedna jako aad."""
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
    """Porovná histogram skupiny s celým P_delivery ve stejných pásmech."""
    if frame[target].isna().any() or not set(frame[target]).issubset(target_order):
        raise ValueError("Histogram vyžaduje známé hodnoty z deklarovaných cílových pásem.")
    subset = frame.loc[condition_mask(frame, condition), target].value_counts()
    global_counts = frame[target].value_counts()
    histogram = {category: int(subset.get(category, 0)) for category in target_order}
    reference_histogram = {category: int(global_counts.get(category, 0)) for category in target_order}
    # CF Base je počet všech objednávek ve skupině. RelMax je podíl nejčetnějšího pásma.
    segment_n, population_n = sum(histogram.values()), len(frame)
    shares = {category: count / segment_n if segment_n else None for category, count in histogram.items()}
    reference_shares = {category: count / population_n if population_n else None
                        for category, count in reference_histogram.items()}
    # Při shodě maxim vyhrává první pásmo v předem deklarovaném pořadí.
    dominant = max(target_order, key=histogram.get) if segment_n else None
    dominant_share = shares[dominant] if dominant is not None else None
    # Stejné pásmo měříme v obou populacích. Rozdíl 0,15 se vykazuje jako 15 p. b.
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
    """Zkontroluje histogram, velikost skupiny a RelMax proti API a prahům."""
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


def _validate_structure(attributes: list[str], max_length: int, epsilon: float) -> None:
    if (not isinstance(attributes, list) or not attributes
            or not all(isinstance(name, str) and name for name in attributes) or len(set(attributes)) != len(attributes)):
        raise ValueError("Úloha vyžaduje neprázdný seznam různých atributů.")
    if type(max_length) is not int or not 1 <= max_length <= len(attributes):
        raise ValueError("Délka podmínky musí být kladná a nejvýše rovna počtu atributů.")
    if isinstance(epsilon, bool) or not isinstance(epsilon, (int, float)) or not isfinite(epsilon) or epsilon <= 0:
        raise ValueError("Numerická tolerance musí být kladná a konečná.")


def validate_ft_parameters(attributes: list[str], quantifiers: dict, max_length: int, epsilon: float) -> None:
    _validate_structure(attributes, max_length, epsilon)
    if not isinstance(quantifiers, dict) or set(quantifiers) != {"Base", "conf", "aad"}:
        raise ValueError("Kvantifikátory musí obsahovat právě Base, conf a aad.")
    if type(quantifiers["Base"]) is not int or quantifiers["Base"] < 1:
        raise ValueError("Base musí být kladné celé číslo.")
    for key in ("conf", "aad"):
        value = quantifiers[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < 0:
            raise ValueError(f"Neplatný kvantifikátor {key}.")
    if quantifiers["conf"] > 1:
        raise ValueError("Confidence musí být v intervalu 0–1.")


def validate_cf_parameters(attributes: list[str], quantifiers: dict, max_length: int,
                           min_difference: float, target_order: list[str], epsilon: float) -> None:
    _validate_structure(attributes, max_length, epsilon)
    if not isinstance(quantifiers, dict) or set(quantifiers) != {"Base", "RelMax"}:
        raise ValueError("Kvantifikátory histogramu musí obsahovat právě Base a RelMax.")
    if type(quantifiers["Base"]) is not int or quantifiers["Base"] < 1:
        raise ValueError("Base musí být kladné celé číslo.")
    for name, value in (("RelMax", quantifiers["RelMax"]), ("min_difference", min_difference)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or not 0 <= value <= 1:
            raise ValueError(f"Neplatný podíl {name}.")
    if (not isinstance(target_order, list) or not target_order
            or not all(isinstance(value, str) and value for value in target_order)
            or len(set(target_order)) != len(target_order)):
        raise ValueError("Cílová pásma musí mít explicitní pořadí různých textových kategorií.")


def _native(value):
    """Převede výstupy knihovny na běžné typy Pythonu pro zápis do JSON."""
    if isinstance(value, dict):
        return {str(key): _native(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_native(item) for item in value]
    return value.item() if hasattr(value, "item") else value


def mine_4ft(frame: pd.DataFrame, *, attributes: list[str], quantifiers: dict, max_length: int,
             log_path: Path, target: str = "low_rating", positive: str = "ano", epsilon: float = 1e-12) -> dict:
    """Najde konjunkce s pevným následkem a vrátí pravidla s ověřenými metrikami."""
    validate_ft_parameters(attributes, quantifiers, max_length, epsilon)
    if target in attributes:
        raise ValueError("Cílový atribut nesmí být v podmínce pravidla.")
    columns = [*attributes, target]
    if frame.empty or not set(columns).issubset(frame.columns):
        raise ValueError("Mining vyžaduje neprázdná data se všemi deklarovanými atributy.")
    if frame[columns].isna().any().any():
        raise ValueError("Mining nepřijímá nekategorizované chybějící hodnoty.")
    matrix = frame[columns].astype(str).copy()
    if not matrix[target].eq(positive).any():
        raise ValueError("Vstup neobsahuje požadovanou cílovou kategorii pro CleverMiner.")
    available = {column: set(matrix[column]) for column in columns}
    # Antecedent spojuje jednotlivé kategorie pomocí AND. Následek určuje target a positive.
    parameters = {
        "proc": "4ftMiner", "quantifiers": dict(quantifiers),
        # Progressbar si pamatuje první stdout i po zavření logu. Další běhy používají textový log.
        "opts": {"disable_progressbar": True, "use_cache": False},
        "ante": {"attributes": [
            {"name": name, "type": "subset", "minlen": 1, "maxlen": 1} for name in attributes
        ], "minlen": 1, "maxlen": max_length, "type": "con"},
        "succ": {"attributes": [{"name": target, "type": "one", "value": positive}],
                 "minlen": 1, "maxlen": 1, "type": "con"},
    }
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8") as log, redirect_stdout(log), redirect_stderr(log):
        print(json.dumps(parameters, ensure_ascii=False, sort_keys=True))
        from cleverminer import cleverminer

        try:
            # Automatické konverze CleverMineru mohou upravit DataFrame na místě.
            miner = cleverminer(df=matrix.copy(deep=True), **parameters)
        except SystemExit as error:
            raise ValueError(f"CleverMiner ukončil úlohu s kódem {error.code}.") from error
        rule_count = miner.get_rulecount()
        if type(rule_count) is not int or rule_count < 0:
            raise ValueError("CleverMiner nevrátil platný počet pravidel.")
        rules = []
        for rule_id in range(1, rule_count + 1):
            # Podmínku obnovujeme ze strukturovaných kategorií API pro přepočet četností.
            condition = {}
            for variable in miner.get_rule_variables(rule_id, "ante"):
                if variable not in attributes:
                    raise ValueError("Pravidlo obsahuje nedeklarovaný vysvětlující atribut.")
                categories = miner.get_rule_categories(rule_id, "ante", variable)
                if len(categories) != 1:
                    raise ValueError("Pravidlo musí používat právě jednu kategorii každého atributu.")
                condition[str(variable)] = category_label(categories[0], available[variable])
            if not 1 <= len(condition) <= max_length:
                raise ValueError("CleverMiner vrátil neočekávanou délku podmínky.")
            if miner.get_rule_variables(rule_id, "succ") != [target]:
                raise ValueError("Pravidlo má neočekávaný následek.")
            conclusion = miner.get_rule_categories(rule_id, "succ", target)
            if len(conclusion) != 1 or category_label(conclusion[0], available[target]) != positive:
                raise ValueError("Pravidlo nemá požadovanou cílovou kategorii.")
            metrics = fourfold_metrics(matrix, condition, target, positive)
            library = _native(miner.get_quantifiers(rule_id))
            verify_fourfold(metrics, miner.get_fourfold(rule_id), library, quantifiers, epsilon)
            rules.append({"rule_id": rule_id, "text": miner.get_ruletext(rule_id).strip(),
                          "condition": dict(sorted(condition.items())), "conclusion": {target: positive},
                          **metrics, "library_quantifiers": library})
        print(f"Nezávisle ověřeno {len(rules)} pravidel.")
    return {"parameters": parameters, "rule_count": rule_count, "verified_rule_count": len(rules), "rules": rules}


def mine_cf(frame: pd.DataFrame, *, attributes: list[str], quantifiers: dict, max_length: int,
            log_path: Path, target_order: list[str], min_difference: float = 0.15,
            target: str = "delivery_band", epsilon: float = 1e-12) -> dict:
    """Najde histogramové skupiny a označí ty s dostatečnou převahou nad referencí."""
    validate_cf_parameters(attributes, quantifiers, max_length, min_difference, target_order, epsilon)
    columns = [*attributes, target]
    if target in attributes:
        raise ValueError("Cíl histogramu nesmí být ve vysvětlující podmínce.")
    if frame.empty or not set(columns).issubset(frame.columns):
        raise ValueError("CFMiner vyžaduje neprázdná data se všemi deklarovanými atributy.")
    if frame[columns].isna().any().any():
        raise ValueError("CFMiner nepřijímá nekategorizované chybějící hodnoty.")
    matrix = frame[columns].astype(str).copy()
    if not set(matrix[target]).issubset(target_order):
        raise ValueError("Vstup obsahuje nedeklarované pásmo cílového histogramu.")
    available = {column: set(matrix[column]) for column in columns}
    parameters = {
        "proc": "CFMiner", "target": target, "quantifiers": dict(quantifiers),
        "opts": {"disable_progressbar": True, "use_cache": False},
        "cond": {"attributes": [
            {"name": name, "type": "subset", "minlen": 1, "maxlen": 1} for name in attributes
        ], "minlen": 1, "maxlen": max_length, "type": "con"},
    }
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8") as log, redirect_stdout(log), redirect_stderr(log):
        print(json.dumps(parameters, ensure_ascii=False, sort_keys=True))
        from cleverminer import cleverminer

        try:
            miner = cleverminer(df=matrix.copy(deep=True), **parameters)
        except SystemExit as error:
            raise ValueError(f"CleverMiner ukončil CF úlohu s kódem {error.code}.") from error
        # API vrací vlastní pořadí pozorovaných pásem. Použijeme jejich názvy.
        library_order = _native(miner.get_dataset_category_list(target))
        labels = [category_label(value, set(target_order)) for value in library_order]
        if len(labels) != len(set(labels)) or set(labels) != available[target]:
            raise ValueError("Doména cíle CleverMineru neodpovídá pozorovaným kategoriím.")
        rule_count = miner.get_rulecount()
        if type(rule_count) is not int or rule_count < 0:
            raise ValueError("CleverMiner nevrátil platný počet histogramů.")
        rules = []
        for rule_id in range(1, rule_count + 1):
            condition = {}
            for variable in miner.get_rule_variables(rule_id, "cond"):
                if variable not in attributes:
                    raise ValueError("Histogram obsahuje nedeklarovaný vysvětlující atribut.")
                categories = miner.get_rule_categories(rule_id, "cond", variable)
                if len(categories) != 1:
                    raise ValueError("Podmínka histogramu musí mít právě jednu kategorii atributu.")
                condition[str(variable)] = category_label(categories[0], available[variable])
            if not 1 <= len(condition) <= max_length:
                raise ValueError("CleverMiner vrátil neočekávanou délku podmínky histogramu.")
            # Převaha nad referencí se posuzuje až nad skupinami nalezenými CleverMinerem.
            metrics = histogram_metrics(matrix, condition, target, target_order, min_difference, epsilon)
            library = _native(miner.get_quantifiers(rule_id))
            raw_histogram = _native(miner.get_hist(rule_id))
            histogram = align_histogram(raw_histogram, library_order, target_order)
            verify_histogram(metrics, histogram, library, quantifiers, epsilon)
            if align_histogram(library["hist"], library_order, target_order) != histogram:
                raise ValueError("Histogram v knihovních kvantifikátorech nesouhlasí s API get_hist.")
            rules.append({"rule_id": rule_id, "text": miner.get_ruletext(rule_id).strip(),
                          "condition": dict(sorted(condition.items())), **metrics,
                          "library_histogram": raw_histogram, "library_quantifiers": library})
        print(f"Nezávisle ověřeno {len(rules)} histogramů. Vybráno {sum(rule['selected'] for rule in rules)}.")
    reference = histogram_metrics(matrix, {}, target, target_order, min_difference, epsilon)
    return {"parameters": parameters, "rule_count": rule_count, "verified_rule_count": len(rules),
            "selected_count": sum(rule["selected"] for rule in rules), "rules": rules,
            "target_order": list(target_order), "library_target_order": library_order,
            "reference_histogram": reference["reference_histogram"],
            "reference_shares": reference["reference_shares"], "min_difference": min_difference}
