import csv
import json
from pathlib import Path

import pandas as pd
import pytest
import yaml

from olist_project.cli import main
from olist_project.io import read_json, sha256_file, write_json
from olist_project.mining import CF_CSV_COLUMNS, load_analysis_config, run_cf


@pytest.fixture
def cf_project(tmp_path):
    root = tmp_path
    (root / "config").mkdir()
    (root / "data/processed").mkdir(parents=True)
    config = yaml.safe_load((Path(__file__).parents[1] / "config/analysis.yaml").read_text())
    config["cf"]["attributes"] = ["customer_state"]
    config["cf"]["max_length"] = 1
    (root / "config/analysis.yaml").write_text(yaml.safe_dump(config))
    # Kontrolní kohorta má odlišné rozdělení a nepředává se mineru.
    frame = pd.DataFrame({
        "order_id": [f"order-{i}" for i in range(1100)],
        "cohort": ["discovery"] * 1000 + ["control"] * 100,
        "order_purchase_timestamp": ["2018-01-01 12:00:00"] * 1000 + ["2018-02-01 12:00:00"] * 100,
        "delivery_eligible": True,
        "customer_state": ["SP"] * 400 + ["RJ"] * 700,
        "delivery_band": ["0-7"] * 320 + ["8-14"] * 80 + ["0-7"] * 180
                         + ["8-14"] * 220 + ["15-21"] * 100 + ["22+"] * 200,
    })
    frame.to_csv(root / "data/processed/P_delivery.csv", index=False)
    write_json(root / "outputs/categories.json", {
        "cutoff": "2018-01-31", "fraction_requested": 0.8,
        "population_sizes": {"P_delivery": 1100},
        "counts": {"P_delivery": {"discovery": 1000, "control": 100}},
        "categories": {"customer_state": ["SP", "RJ"], "delivery_band": ["0-7", "8-14", "15-21", "22+"]},
        "population_definitions": {"P_delivery": "Delivered orders with known nonnegative delivery interval"},
    })
    write_json(root / "data/raw/source.json", {"fixture": True})
    return root


def test_cf_cli_exports_main_discovery_histograms_and_provenance(cf_project, capsys):
    root = cf_project
    assert main(["--root", str(root), "mine-cf"]) == 0
    assert "1000 objednávek; nálezů 1, vybraných 1" in capsys.readouterr().out
    result = read_json(root / "outputs/cf.json")
    assert result["population"] == "P_delivery" and result["cohort"] == "discovery"
    assert result["population_n"] == 1000 and result["status"] == "complete"
    assert result["rule_count"] == result["verified_rule_count"] == result["selected_count"] == 1
    rule = result["rules"][0]
    assert rule["condition"] == {"customer_state": "SP"}
    assert rule["histogram"] == {"0-7": 320, "8-14": 80, "15-21": 0, "22+": 0}
    assert rule["difference_pp"] == pytest.approx(30)
    for key, path in {"input_sha256": "data/processed/P_delivery.csv", "categories_sha256": "outputs/categories.json",
                      "config_sha256": "config/analysis.yaml", "source_manifest_sha256": "data/raw/source.json"}.items():
        assert result[key] == sha256_file(root / path)
    assert result["versions"]["cleverminer"] == "1.2.8"
    csv_path = root / "outputs/cf.csv"
    with csv_path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 1 and rows[0]["selected"] == "True"
    assert json.loads(rows[0]["histogram"]) == rule["histogram"]
    assert json.loads(rows[0]["reference_shares"]) == rule["reference_shares"]
    assert float(rows[0]["difference_pp"]) == rule["difference_pp"]
    assert b"\r\n" not in csv_path.read_bytes()
    assert "Starting to mine rules" in (root / "outputs/cf.log").read_text()
    assert not (root / "outputs/ft.json").exists()


def test_cf_no_findings_exports_csv_header(cf_project):
    path = cf_project / "config/analysis.yaml"
    config = yaml.safe_load(path.read_text())
    config["cf"]["quantifiers"]["Base"] = 1001
    path.write_text(yaml.safe_dump(config))
    result = run_cf(cf_project)
    assert result["status"] == "complete" and result["rule_count"] == result["selected_count"] == 0
    with (cf_project / "outputs/cf.csv").open(newline="") as stream:
        assert list(csv.reader(stream)) == [list(CF_CSV_COLUMNS)]


def test_unselected_cf_finding_remains_in_both_exports(cf_project):
    path = cf_project / "config/analysis.yaml"
    config = yaml.safe_load(path.read_text())
    config["cf"]["min_difference"] = 0.4
    path.write_text(yaml.safe_dump(config))
    result = run_cf(cf_project)
    assert result["rule_count"] == 1 and result["selected_count"] == 0
    assert read_json(cf_project / "outputs/cf.json")["rules"][0]["selected"] is False
    with (cf_project / "outputs/cf.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 1 and rows[0]["selected"] == "False"


@pytest.mark.parametrize("fault", ["delivery_band", "delivery_days", "max_length", "base", "relmax", "difference", "target_order", "population", "target"])
def test_invalid_or_leaking_cf_config_is_rejected(cf_project, fault):
    path = cf_project / "config/analysis.yaml"
    config = yaml.safe_load(path.read_text())
    task = config["cf"]
    if fault in {"delivery_band", "delivery_days"}:
        task["attributes"] = [fault]
    elif fault == "max_length":
        task["attributes"] = ["customer_state", "main_category_group", "goods_value_band"]
        task["max_length"] = 3
    elif fault == "base":
        task["quantifiers"]["Base"] = True
    elif fault == "relmax":
        task["quantifiers"]["RelMax"] = 1.1
    elif fault == "difference":
        task["min_difference"] = float("nan")
    elif fault == "target_order":
        task["target_order"].reverse()
    elif fault == "population":
        task["population"] = "P_review"
    else:
        task["target"] = "low_rating"
    path.write_text(yaml.safe_dump(config))
    with pytest.raises(ValueError):
        load_analysis_config(path)


@pytest.mark.parametrize("fault", ["flag", "cohort", "category"])
def test_invalid_delivery_data_are_rejected(cf_project, fault):
    path = cf_project / "data/processed/P_delivery.csv"
    frame = pd.read_csv(path)
    if fault == "flag":
        frame.loc[0, "delivery_eligible"] = False
    elif fault == "cohort":
        frame.loc[0, "order_purchase_timestamp"] = "2018-02-01 12:00:00"
    else:
        frame.loc[0, "delivery_band"] = "Missing"
    frame.to_csv(path, index=False)
    with pytest.raises(ValueError):
        run_cf(cf_project)
    assert not (cf_project / "outputs/cf.json").exists()


def test_failed_cf_verification_preserves_all_previous_outputs(cf_project, monkeypatch):
    root = cf_project
    previous = {f"{kind}.{extension}": f"previous {kind}.{extension}\n"
                for kind in ("cf", "ft") for extension in ("json", "csv", "log")}
    for name, content in previous.items():
        (root / "outputs" / name).write_text(content)

    def failed_miner(*args, **kwargs):
        kwargs["log_path"].write_text("histogram failed\n")
        raise ValueError("Histogram nesouhlasí")

    monkeypatch.setattr("olist_project.mining.mine_cf", failed_miner)
    with pytest.raises(ValueError, match="Histogram"):
        run_cf(root)
    assert all((root / "outputs" / name).read_text() == content for name, content in previous.items())
    assert (root / ".cache/cf-failed.log").read_text() == "histogram failed\n"
    assert not list((root / "outputs").glob(".cf-*"))
