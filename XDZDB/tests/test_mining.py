from copy import deepcopy
import csv
import json
from pathlib import Path

import pandas as pd
import pytest
import yaml

from olist_project.cli import main
from olist_project.io import read_json, sha256_file, write_json
from olist_project.mining import FT_CSV_COLUMNS, load_analysis_config, run_ft


@pytest.fixture
def mining_project(tmp_path):
    root = tmp_path
    (root / "config").mkdir()
    (root / "data/processed").mkdir(parents=True)
    config = yaml.safe_load((Path(__file__).parents[1] / "config/analysis.yaml").read_text())
    config["ft"]["attributes"] = ["delay_band"]
    config["ft"]["max_length"] = 1
    (root / "config/analysis.yaml").write_text(yaml.safe_dump(config))
    # Kontrola má jiný podíl cíle; prvních 240 recenzí patří jen do hlavní populace.
    frame = pd.DataFrame({
        "order_id": [f"order-{i}" for i in range(1100)],
        "cohort": ["discovery"] * 1000 + ["control"] * 100,
        "order_purchase_timestamp": ["2018-01-01 12:00:00"] * 1000 + ["2018-02-01 12:00:00"] * 100,
        "review_eligible": True,
        "review_after_delivery_eligible": [False] * 240 + [True] * 860,
        "delay_band": ["A"] * 400 + ["B"] * 700,
        "low_rating": ["ano"] * 240 + ["ne"] * 160 + ["ano"] * 60 + ["ne"] * 540 + ["ano"] * 100,
    })
    frame.to_csv(root / "data/processed/P_review.csv", index=False)
    write_json(root / "outputs/categories.json", {
        "cutoff": "2018-01-31", "fraction_requested": 0.8,
        "population_sizes": {"P_review": 1100, "P_review_after_delivery": 860},
        "counts": {"P_review": {"discovery": 1000, "control": 100}},
        "categories": {"delay_band": ["A", "B"], "low_rating": ["ne", "ano"]},
        "population_definitions": {"P_review": "Main population including answers before delivery"},
    })
    write_json(root / "data/raw/source.json", {"fixture": True})
    return root


def test_actual_pipeline_uses_only_main_discovery_and_exports_verified_rules(mining_project, capsys):
    root = mining_project
    input_hash = sha256_file(root / "data/processed/P_review.csv")
    assert main(["mine-ft", "--root", str(root)]) == 0
    assert "1000 objednávek, 1 pravidel" in capsys.readouterr().out
    result = read_json(root / "outputs/ft.json")
    assert result["status"] == "complete"
    assert result["population"] == "P_review" and result["cohort"] == "discovery"
    assert result["population_n"] == 1000 and result["positive_n"] == 300
    assert result["reference"] == 0.3
    assert result["rules"][0]["fourfold"] == [240, 160, 60, 540]
    assert result["rule_count"] == result["verified_rule_count"] == 1
    assert result["input_sha256"] == input_hash == sha256_file(root / "data/processed/P_review.csv")
    assert result["categories_sha256"] == sha256_file(root / "outputs/categories.json")
    assert result["config_sha256"] == sha256_file(root / "config/analysis.yaml")
    assert result["source_manifest_sha256"] == sha256_file(root / "data/raw/source.json")
    assert result["versions"]["cleverminer"] == "1.2.8"
    with (root / "outputs/ft.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 1
    assert json.loads(rows[0]["condition"]) == {"delay_band": "A"}
    assert [int(rows[0][cell]) for cell in "abcd"] == [240, 160, 60, 540]
    assert float(rows[0]["lift"]) == 2.0
    assert b"\r\n" not in (root / "outputs/ft.csv").read_bytes()
    assert "Starting to mine rules" in (root / "outputs/ft.log").read_text()


def test_no_rules_is_a_completed_run_with_csv_header(mining_project):
    config_path = mining_project / "config/analysis.yaml"
    config = yaml.safe_load(config_path.read_text())
    config["ft"]["quantifiers"]["Base"] = 1001
    config_path.write_text(yaml.safe_dump(config))
    result = run_ft(mining_project)
    assert result["status"] == "complete" and result["rule_count"] == 0
    with (mining_project / "outputs/ft.csv").open(newline="") as stream:
        assert list(csv.reader(stream)) == [list(FT_CSV_COLUMNS)]


@pytest.mark.parametrize("fault", ["cutoff", "unknown_category", "duplicate_order", "population_count", "split_fraction", "old_population"])
def test_inconsistent_prepared_data_are_rejected(mining_project, fault):
    root = mining_project
    path = root / "outputs/categories.json"
    metadata = read_json(path)
    if fault == "cutoff":
        metadata["cutoff"] = "2018-02-02"
    elif fault == "population_count":
        metadata["population_sizes"]["P_review"] += 1
    elif fault == "split_fraction":
        metadata["fraction_requested"] = 0.9
    elif fault == "old_population":
        del metadata["population_sizes"]["P_review_after_delivery"]
    else:
        csv_path = root / "data/processed/P_review.csv"
        frame = pd.read_csv(csv_path)
        if fault == "unknown_category":
            frame.loc[0, "delay_band"] = "undeclared"
        else:
            frame.loc[0, "order_id"] = frame.loc[1, "order_id"]
        frame.to_csv(csv_path, index=False)
    write_json(path, metadata)
    with pytest.raises(ValueError):
        run_ft(root)
    assert not (root / "outputs/ft.json").exists()


@pytest.mark.parametrize("fault", ["leaked_target", "answer_timing", "long_condition", "negative_base", "bool_base", "bad_confidence", "nan_aad", "zero_epsilon", "population", "target"])
def test_invalid_or_leaking_config_is_rejected(mining_project, fault):
    path = mining_project / "config/analysis.yaml"
    config = deepcopy(yaml.safe_load(path.read_text()))
    task = config["ft"]
    if fault == "leaked_target":
        task["attributes"] = ["review_score"]
    elif fault == "answer_timing":
        task["attributes"] = ["review_timing"]
    elif fault == "long_condition":
        task["attributes"] = ["delay_band", "goods_value_band", "freight_ratio_band", "item_count_band"]
        task["max_length"] = 4
    elif fault == "negative_base":
        task["quantifiers"]["Base"] = -1
    elif fault == "bool_base":
        task["quantifiers"]["Base"] = True
    elif fault == "bad_confidence":
        task["quantifiers"]["conf"] = 1.1
    elif fault == "nan_aad":
        task["quantifiers"]["aad"] = float("nan")
    elif fault == "zero_epsilon":
        config["epsilon"] = 0
    elif fault == "population":
        config["population"] = "P_review_after_delivery"
    else:
        task["target"]["value"] = "ne"
    path.write_text(yaml.safe_dump(config))
    with pytest.raises(ValueError):
        load_analysis_config(path)


def test_failed_verification_preserves_previous_outputs(mining_project, monkeypatch):
    root = mining_project
    previous = {name: f"previous {name}\n" for name in ("ft.json", "ft.csv", "ft.log")}
    for name, content in previous.items():
        (root / "outputs" / name).write_text(content)

    def failed_miner(*args, **kwargs):
        kwargs["log_path"].write_text("verification failed\n")
        raise ValueError("Metrika conf nesouhlasí")

    monkeypatch.setattr("olist_project.mining.mine_4ft", failed_miner)
    with pytest.raises(ValueError, match="conf"):
        run_ft(root)
    for name, content in previous.items():
        assert (root / "outputs" / name).read_text() == content
    assert (root / ".cache/ft-failed.log").read_text() == "verification failed\n"
    assert not list((root / "outputs").glob(".ft-*"))
