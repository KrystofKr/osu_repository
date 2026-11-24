"""Spuštění analytických úloh nad připravenými průzkumnými populacemi."""

import csv
from datetime import UTC, datetime
from importlib.metadata import version
import json
from math import isclose
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import yaml

from .features import POPULATION_FLAGS, read_categorized_csv
from .io import read_json, sha256_file, write_json
from .miners.cleverminer_tasks import mine_4ft, mine_cf, validate_cf_parameters, validate_ft_parameters
from .state import invalidate_active_run, project_lock


FT_ATTRIBUTES = frozenset((
    "delay_band", "goods_value_band", "freight_ratio_band", "item_count_band",
    "seller_count_band", "main_category_group", "cross_state_band",
))
CF_ATTRIBUTES = frozenset((
    "customer_state", "main_category_group", "goods_value_band", "item_count_band",
    "seller_count_band", "cross_state_band",
))
CF_TARGET_ORDER = ("0-7", "8-14", "15-21", "22+")
FT_CSV_COLUMNS = (
    "rule_id", "text", "condition", "conclusion", "a", "b", "c", "d", "base", "segment_n",
    "population_n", "confidence", "support", "reference", "lift", "aad",
    "run_id", "control_status", "stable_thresholds", "control",
)
CF_CSV_COLUMNS = (
    "rule_id", "text", "condition", "base", "segment_n", "population_n", "support",
    "histogram", "shares", "reference_histogram", "reference_shares", "dominant_band",
    "dominant_share", "reference_share", "difference_pp", "selected",
    "run_id", "control_status", "stable_thresholds", "control",
)


def load_analysis_config(path: Path) -> dict:
    try:
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ValueError(f"Neplatná YAML konfigurace: {error}") from error
    fields = {"contract", "population", "cohort", "split_fraction", "epsilon", "ft"}
    if not isinstance(config, dict) or not fields.issubset(config) or not set(config).issubset(fields | {"cf"}):
        raise ValueError("Konfigurace musí obsahovat contract, population, cohort, split_fraction, epsilon a ft.")
    if (config["contract"] != "Olist-main-review" or config["population"] != "P_review"
            or config["cohort"] != "discovery"):
        raise ValueError("AO1 používá kontrakt Olist-main-review a hlavní P_review.discovery.")
    task = config["ft"]
    if not isinstance(task, dict) or set(task) != {"attributes", "max_length", "quantifiers", "target"}:
        raise ValueError("Neplatná struktura konfigurace ft.")
    validate_ft_parameters(task["attributes"], task["quantifiers"], task["max_length"], config["epsilon"])
    if task["max_length"] > 3 or not set(task["attributes"]).issubset(FT_ATTRIBUTES):
        raise ValueError("AO1 připouští jen deklarované vlastnosti objednávky a délku nejvýše 3.")
    if task["target"] != {"name": "low_rating", "value": "ano"}:
        raise ValueError("AO1 má pevný cíl low_rating=ano.")
    fraction = config["split_fraction"]
    if isinstance(fraction, bool) or not isinstance(fraction, (int, float)) or not 0 < fraction <= 1:
        raise ValueError("Neplatný podíl průzkumné kohorty.")
    if "cf" in config:
        task = config["cf"]
        if not isinstance(task, dict) or set(task) != {"population", "attributes", "max_length", "quantifiers", "target", "target_order", "min_difference"}:
            raise ValueError("Neplatná struktura konfigurace cf.")
        validate_cf_parameters(task["attributes"], task["quantifiers"], task["max_length"],
                               task["min_difference"], task["target_order"], config["epsilon"])
        if task["max_length"] > 2 or not set(task["attributes"]).issubset(CF_ATTRIBUTES):
            raise ValueError("AO2 připouští jen deklarované vlastnosti objednávky a délku nejvýše 2.")
        if (task["population"] != "P_delivery" or task["target"] != "delivery_band"
                or task["target_order"] != list(CF_TARGET_ORDER)):
            raise ValueError("AO2 vyžaduje P_delivery a pořadí pásem delivery_band 0-7, 8-14, 15-21, 22+.")
    return config


def read_population(root: Path, config: dict, metadata: dict, *, population: str,
                    attributes: list[str], target: str) -> pd.DataFrame:
    if population == "P_review" and "P_review_after_delivery" not in metadata.get("population_sizes", {}):
        raise ValueError("Připravená data nerozlišují hlavní a doplňkovou populaci. Spusťte prepare.")
    if not isclose(config["split_fraction"], metadata["fraction_requested"], rel_tol=0, abs_tol=config["epsilon"]):
        raise ValueError("Konfigurace neodpovídá zmrazenému časovému rozdělení.")
    frame = read_categorized_csv(root / f"data/processed/{population}.csv")
    flag = POPULATION_FLAGS[population]
    required = {"order_id", "cohort", flag, "order_purchase_timestamp", target, *attributes}
    if population == "P_review":
        required.add("review_after_delivery_eligible")
    if not required.issubset(frame.columns):
        raise ValueError(f"CSV populace {population} nemá všechny požadované sloupce.")
    if frame.order_id.isna().any() or not frame.order_id.is_unique or not frame[flag].eq(True).all():
        raise ValueError(f"CSV musí obsahovat unikátní objednávky populace {population}.")
    counts = {period: int(frame.cohort.eq(period).sum()) for period in ("discovery", "control")}
    if (len(frame) != metadata["population_sizes"][population] or counts != metadata["counts"][population]
            or sum(counts.values()) != len(frame)):
        raise ValueError("Počty CSV nesouhlasí s metadaty hlavní populace a kohort.")
    purchase = pd.to_datetime(frame["order_purchase_timestamp"], format="%Y-%m-%d %H:%M:%S", errors="coerce")
    expected_discovery = purchase.dt.normalize().le(pd.Timestamp(metadata["cutoff"]))
    if purchase.isna().any() or not expected_discovery.eq(frame.cohort.eq("discovery")).all():
        raise ValueError("Časová kohorta CSV neodpovídá zmrazenému datu nákupu.")
    for column in [*attributes, target]:
        if frame[column].isna().any() or not set(frame[column]).issubset(metadata["categories"][column]):
            raise ValueError(f"Atribut {column} obsahuje neznámé nebo nedeklarované kategorie.")
    return frame


def _control_columns(rule: dict) -> dict:
    control = rule.get("control")
    return {"control_status": control["status"] if control else None,
            "stable_thresholds": control["stable_thresholds"] if control else None,
            "control": json.dumps(control, ensure_ascii=False, sort_keys=True) if control else None}


def write_ft_csv(path: Path, rules: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FT_CSV_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for rule in rules:
            row = {key: rule[key] for key in FT_CSV_COLUMNS if key in rule}
            row.update(dict(zip(("a", "b", "c", "d"), rule["fourfold"])))
            row.update(_control_columns(rule))
            for key in ("condition", "conclusion"):
                row[key] = json.dumps(rule[key], ensure_ascii=False, sort_keys=True)
            writer.writerow(row)


def write_cf_csv(path: Path, rules: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=CF_CSV_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for rule in rules:
            row = {key: rule.get(key) for key in CF_CSV_COLUMNS}
            row.update(_control_columns(rule))
            for key in ("condition", "histogram", "shares", "reference_histogram", "reference_shares"):
                row[key] = json.dumps(rule[key], ensure_ascii=False, sort_keys=True)
            writer.writerow(row)


def _run_task(root: Path, config_path: Path | None, kind: str) -> dict:
    with project_lock(root):
        return _run_locked_task(root, config_path, kind)


def _run_locked_task(root: Path, config_path: Path | None, kind: str) -> dict:
    root = root.resolve()
    config_path = root / (config_path if config_path is not None else Path("config/analysis.yaml"))
    config = load_analysis_config(config_path)
    if kind not in config:
        raise ValueError(f"Konfigurace neobsahuje analytickou úlohu {kind}.")
    task = config[kind]
    population = config["population"] if kind == "ft" else task["population"]
    target = task["target"]["name"] if kind == "ft" else task["target"]
    metadata_path = root / "outputs/categories.json"
    if not metadata_path.is_file() or not (root / f"data/processed/{population}.csv").is_file():
        raise ValueError("Chybějí připravené populace. Nejprve spusťte olist-guha prepare.")
    metadata = read_json(metadata_path)
    population_frame = read_population(root, config, metadata, population=population, attributes=task["attributes"], target=target)
    frame = population_frame.loc[population_frame.cohort.eq("discovery")].copy()
    started = datetime.now(UTC).isoformat()
    outputs = root / "outputs"
    outputs.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=f".{kind}-", dir=outputs) as temporary:
        staging = Path(temporary)
        try:
            arguments = {"attributes": task["attributes"], "quantifiers": task["quantifiers"],
                         "max_length": task["max_length"], "epsilon": config["epsilon"],
                         "log_path": staging / f"{kind}.log", "target": target}
            if kind == "ft":
                result = mine_4ft(frame, **arguments, positive=task["target"]["value"])
                result.update({"positive_n": int(frame.low_rating.eq("ano").sum()),
                               "reference": float(frame.low_rating.eq("ano").mean())})
            else:
                result = mine_cf(frame, **arguments, target_order=task["target_order"], min_difference=task["min_difference"])
            result.update({
                "status": "complete", "contract": config["contract"], "procedure": "4ftMiner" if kind == "ft" else "CFMiner",
                "population": population, "cohort": "discovery", "population_n": len(frame),
                "population_definition": metadata["population_definitions"][population],
                "cutoff": metadata["cutoff"], "epsilon": config["epsilon"],
                "started_utc": started, "completed_utc": datetime.now(UTC).isoformat(),
                "versions": {name: version(name) for name in ("cleverminer", "pandas", "numpy")},
                "input_sha256": sha256_file(root / f"data/processed/{population}.csv"),
                "categories_sha256": sha256_file(metadata_path), "config_sha256": sha256_file(config_path),
                "source_manifest_sha256": sha256_file(root / "data/raw/source.json"),
                "config": config,
            })
            write_json(staging / f"{kind}.json", result)
            writer = write_ft_csv if kind == "ft" else write_cf_csv
            writer(staging / f"{kind}.csv", result["rules"])
        except Exception:
            if (staging / f"{kind}.log").exists():
                failed_log = root / f".cache/{kind}-failed.log"
                failed_log.parent.mkdir(parents=True, exist_ok=True)
                (staging / f"{kind}.log").replace(failed_log)
            raise
        invalidate_active_run(root, f"mine-{kind}")
        for filename in (f"{kind}.json", f"{kind}.csv", f"{kind}.log"):
            (staging / filename).replace(outputs / filename)
    return result


def run_ft(root: Path, config_path: Path | None = None) -> dict:
    return _run_task(root, config_path, "ft")


def run_cf(root: Path, config_path: Path | None = None) -> dict:
    return _run_task(root, config_path, "cf")
