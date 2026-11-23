"""Spuštění AO1 nad připravenou průzkumnou populací a export výsledků."""

import csv
from datetime import UTC, datetime
from importlib.metadata import version
import json
from math import isclose
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd
import yaml

from .features import read_categorized_csv
from .io import read_json, sha256_file, write_json
from .miners.cleverminer_tasks import mine_4ft, validate_ft_parameters


FT_ATTRIBUTES = frozenset((
    "delay_band", "goods_value_band", "freight_ratio_band", "item_count_band",
    "seller_count_band", "main_category_group", "cross_state_band",
))
FT_CSV_COLUMNS = (
    "rule_id", "text", "condition", "conclusion", "a", "b", "c", "d", "base", "segment_n",
    "population_n", "confidence", "support", "reference", "lift", "aad",
)


def load_analysis_config(path: Path) -> dict:
    try:
        config = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ValueError(f"Neplatná YAML konfigurace: {error}") from error
    fields = {"contract", "population", "cohort", "split_fraction", "epsilon", "ft"}
    if not isinstance(config, dict) or set(config) != fields:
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
    return config


def _discovery_input(root: Path, config: dict, metadata: dict) -> pd.DataFrame:
    if "P_review_after_delivery" not in metadata.get("population_sizes", {}):
        raise ValueError("Připravená data nerozlišují hlavní a doplňkovou populaci. Spusťte prepare.")
    if not isclose(config["split_fraction"], metadata["fraction_requested"], rel_tol=0, abs_tol=config["epsilon"]):
        raise ValueError("Konfigurace neodpovídá zmrazenému časovému rozdělení.")
    frame = read_categorized_csv(root / "data/processed/P_review.csv")
    required = {"order_id", "cohort", "review_eligible", "review_after_delivery_eligible", "order_purchase_timestamp",
                config["ft"]["target"]["name"], *config["ft"]["attributes"]}
    if not required.issubset(frame.columns):
        raise ValueError("CSV hlavní populace nemá všechny požadované sloupce.")
    if frame.order_id.isna().any() or not frame.order_id.is_unique or not frame.review_eligible.eq(True).all():
        raise ValueError("CSV musí obsahovat unikátní objednávky hlavní P_review.")
    counts = {period: int(frame.cohort.eq(period).sum()) for period in ("discovery", "control")}
    if (len(frame) != metadata["population_sizes"]["P_review"] or counts != metadata["counts"]["P_review"]
            or sum(counts.values()) != len(frame)):
        raise ValueError("Počty CSV nesouhlasí s metadaty hlavní populace a kohort.")
    purchase = pd.to_datetime(frame["order_purchase_timestamp"], format="%Y-%m-%d %H:%M:%S", errors="coerce")
    expected_discovery = purchase.dt.normalize().le(pd.Timestamp(metadata["cutoff"]))
    if purchase.isna().any() or not expected_discovery.eq(frame.cohort.eq("discovery")).all():
        raise ValueError("Časová kohorta CSV neodpovídá zmrazenému datu nákupu.")
    selected = frame.loc[frame.cohort.eq("discovery")].copy()
    for column in [*config["ft"]["attributes"], config["ft"]["target"]["name"]]:
        if selected[column].isna().any() or not set(selected[column]).issubset(metadata["categories"][column]):
            raise ValueError(f"Atribut {column} obsahuje neznámé nebo nedeklarované kategorie.")
    return selected


def write_ft_csv(path: Path, rules: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FT_CSV_COLUMNS)
        writer.writeheader()
        for rule in rules:
            row = {key: rule[key] for key in FT_CSV_COLUMNS if key in rule}
            row.update(dict(zip(("a", "b", "c", "d"), rule["fourfold"])))
            for key in ("condition", "conclusion"):
                row[key] = json.dumps(rule[key], ensure_ascii=False, sort_keys=True)
            writer.writerow(row)


def run_ft(root: Path, config_path: Path | None = None) -> dict:
    root = root.resolve()
    config_path = root / (config_path if config_path is not None else Path("config/analysis.yaml"))
    config = load_analysis_config(config_path)
    metadata_path = root / "outputs/categories.json"
    if not metadata_path.is_file() or not (root / "data/processed/P_review.csv").is_file():
        raise ValueError("Chybějí připravené populace. Nejprve spusťte olist-guha prepare.")
    metadata = read_json(metadata_path)
    frame = _discovery_input(root, config, metadata)
    started = datetime.now(UTC).isoformat()
    outputs = root / "outputs"
    outputs.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".ft-", dir=outputs) as temporary:
        staging = Path(temporary)
        try:
            task = config["ft"]
            result = mine_4ft(
                frame, attributes=task["attributes"], quantifiers=task["quantifiers"],
                max_length=task["max_length"], epsilon=config["epsilon"], log_path=staging / "ft.log",
                target=task["target"]["name"], positive=task["target"]["value"],
            )
            result.update({
                "status": "complete", "contract": config["contract"], "procedure": "4ftMiner",
                "population": "P_review", "cohort": "discovery", "population_n": len(frame),
                "positive_n": int(frame.low_rating.eq("ano").sum()),
                "reference": float(frame.low_rating.eq("ano").mean()),
                "population_definition": metadata["population_definitions"]["P_review"],
                "cutoff": metadata["cutoff"], "epsilon": config["epsilon"],
                "started_utc": started, "completed_utc": datetime.now(UTC).isoformat(),
                "versions": {name: version(name) for name in ("cleverminer", "pandas", "numpy")},
                "input_sha256": sha256_file(root / "data/processed/P_review.csv"),
                "categories_sha256": sha256_file(metadata_path), "config_sha256": sha256_file(config_path),
                "source_manifest_sha256": sha256_file(root / "data/raw/source.json"),
                "config": config,
            })
            write_json(staging / "ft.json", result)
            write_ft_csv(staging / "ft.csv", result["rules"])
        except Exception:
            if (staging / "ft.log").exists():
                failed_log = root / ".cache/ft-failed.log"
                failed_log.parent.mkdir(parents=True, exist_ok=True)
                (staging / "ft.log").replace(failed_log)
            raise
        for filename in ("ft.json", "ft.csv", "ft.log"):
            (staging / filename).replace(outputs / filename)
    return result
