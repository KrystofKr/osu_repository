"""Úloha 4ftMiner přes strukturované Python API CleverMineru."""

from contextlib import redirect_stderr, redirect_stdout
import json
from math import isfinite
from pathlib import Path

import pandas as pd

from ..evaluate import fourfold_metrics, verify_fourfold
from .common import category_label


def validate_ft_parameters(attributes: list[str], quantifiers: dict, max_length: int, epsilon: float) -> None:
    if (not isinstance(attributes, list) or not attributes
            or not all(isinstance(name, str) and name for name in attributes) or len(set(attributes)) != len(attributes)):
        raise ValueError("Úloha vyžaduje neprázdný seznam různých atributů.")
    if type(max_length) is not int or not 1 <= max_length <= len(attributes):
        raise ValueError("Délka podmínky musí být kladná a nejvýše rovna počtu atributů.")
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
    if isinstance(epsilon, bool) or not isinstance(epsilon, (int, float)) or not isfinite(epsilon) or epsilon <= 0:
        raise ValueError("Numerická tolerance musí být kladná a konečná.")


def _native(value):
    if isinstance(value, dict):
        return {str(key): _native(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_native(item) for item in value]
    return value.item() if hasattr(value, "item") else value


def mine_4ft(frame: pd.DataFrame, *, attributes: list[str], quantifiers: dict, max_length: int,
             log_path: Path, target: str = "low_rating", positive: str = "ano", epsilon: float = 1e-12) -> dict:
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
    parameters = {
        "proc": "4ftMiner", "quantifiers": dict(quantifiers),
        # Progressbar si pamatuje první stdout i po zavření logu; další běhy používají textový log.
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
