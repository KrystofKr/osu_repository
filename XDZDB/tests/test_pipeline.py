from copy import deepcopy
import csv
from datetime import datetime, timedelta
import json
from pathlib import Path

import nbformat
import pandas as pd
import pytest
import yaml

from olist_project import notebook as notebook_module, pipeline, source, state
from olist_project.cli import main
from olist_project.export import FIGURE_PATHS, read_presentation
from olist_project.io import read_json, sha256_file, write_json
from olist_project.prepare import SCHEMAS


@pytest.fixture
def pipeline_project(tmp_path, monkeypatch):
    root = tmp_path
    (root / "config").mkdir()
    raw = root / "data/raw"
    raw.mkdir(parents=True)
    config = yaml.safe_load((Path(__file__).parents[1] / "config/analysis.yaml").read_text())
    config["ft"]["attributes"], config["ft"]["max_length"] = ["item_count_band"], 1
    config["cf"]["attributes"], config["cf"]["max_length"] = ["customer_state"], 1
    (root / "config/analysis.yaml").write_text(yaml.safe_dump(config))
    rows = {name: [] for name in SCHEMAS}
    rows["customers"] = [{"customer_id": "SP", "customer_unique_id": "SP", "customer_state": "SP"},
                         {"customer_id": "RJ", "customer_unique_id": "RJ", "customer_state": "RJ"}]
    rows["products"] = [{"product_id": "p", "product_category_name": "alpha"}]
    rows["sellers"] = [{"seller_id": "s", "seller_state": "SP"}]
    days = [4] * 320 + [10] * 80 + [4] * 180 + [10] * 220 + [18] * 100 + [25] * 100 + [10] * 100
    scores = [1] * 240 + [5] * 160 + [1] * 60 + [5] * 540 + [1] * 4 + [5] * 36 + [1] * 6 + [5] * 54
    for index in range(1100):
        group_a = index < 400 or 1000 <= index < 1040
        purchase = datetime(2018, 1 if index < 1000 else 2, 1, 12)
        delivered = purchase + timedelta(days=days[index])
        order_id = f"o{index:04d}"
        rows["orders"].append({"order_id": order_id, "customer_id": "SP" if group_a else "RJ", "order_status": "delivered",
                               "order_purchase_timestamp": purchase, "order_delivered_customer_date": delivered,
                               "order_estimated_delivery_date": delivered + timedelta(days=3)})
        count = 1 if group_a else 2
        for item in range(count):
            rows["order_items"].append({"order_id": order_id, "order_item_id": item + 1, "product_id": "p", "seller_id": "s",
                                        "price": "10.00" if count == 1 else "5.00", "freight_value": "1.00" if count == 1 else "0.50"})
        rows["order_payments"].append({"order_id": order_id, "payment_sequential": 1, "payment_type": "credit_card",
                                      "payment_installments": 1, "payment_value": "11.00"})
        rows["order_reviews"].append({"review_id": f"r{index}", "order_id": order_id, "review_score": scores[index],
                                     "review_answer_timestamp": delivered + timedelta(days=1)})
    hashes = {}
    for name, columns in SCHEMAS.items():
        frame = pd.DataFrame([{column: row.get(column, "") for column in columns} for row in rows[name]], columns=columns)
        filename = source.SOURCE_FILES[name]
        frame.to_csv(raw / filename, index=False, date_format="%Y-%m-%d %H:%M:%S")
        hashes[filename] = sha256_file(raw / filename)
    monkeypatch.setattr(source, "FILE_HASHES", hashes)
    write_json(raw / "source.json", {"version": 2, "archive_sha256": source.ARCHIVE_SHA256, "files": hashes})
    return root


def output_snapshot(root):
    names = [*pipeline.DATA_PATHS, *[f"outputs/{name}" for name in pipeline.OUTPUT_NAMES], *FIGURE_PATHS, "outputs/metadata.json"]
    return {name: sha256_file(root / name) for name in names if (root / name).is_file()}


def last_failed(root):
    values = [read_json(path) for path in (root / "outputs/runs").glob("*/metadata.json")]
    return next(value for value in values if value["status"] == "failed")


def test_real_pipeline_control_identity_archives_and_csv(pipeline_project, capsys):
    root = pipeline_project
    notebook = root / "notebooks/analysis.ipynb"
    notebook.parent.mkdir()
    notebook.write_text("previous notebook")
    assert main(["run", "--root", str(root), "--no-documents"]) == 0
    metadata = read_json(root / "outputs/metadata.json")
    run_id = metadata["run_id"]
    assert run_id in capsys.readouterr().out
    assert metadata["status"] == "complete" and metadata["error"] is None
    assert metadata["notebook_executed"] is False and metadata["notebook"] is None
    assert notebook.read_text() == "previous notebook"
    assert "notebooks/analysis.ipynb" not in metadata["artifact_sha256"]
    archive = root / "outputs/runs" / run_id
    assert read_json(archive / "metadata.json") == metadata
    assert sha256_file(archive / "frozen.json") == metadata["frozen_sha256"]
    frozen = read_json(archive / "frozen.json")
    assert frozen["config"] == metadata["config"]
    assert frozen["categories"] == read_json(root / "outputs/categories.json")
    assert metadata["code_sha256"] == pipeline.code_hashes()
    for name, expected in metadata["artifact_sha256"].items():
        assert sha256_file(root / name) == expected
    for name in pipeline.OUTPUT_NAMES:
        assert sha256_file(archive / name) == sha256_file(root / "outputs" / name)
    presentation = read_presentation(root)
    assert presentation["selection"]["control_used_for_selection"] is False
    assert [rule["rule_id"] for rule in presentation["ft"]] == [1]
    assert [rule["rule_id"] for rule in presentation["cf"]] == [1]
    assert sum(row["n"] for row in presentation["tables"]["scores"]) == 1000
    assert sum(row["n"] for row in presentation["tables"]["scores"][:2]) == 300
    for name in FIGURE_PATHS:
        assert sha256_file(archive / name) == sha256_file(root / name)
    for name in ("quality.json", "categories.json", "diagnostics.json", "frozen.json", "ft.json", "cf.json"):
        assert read_json(root / "outputs" / name)["run_id"] == run_id
    ft, cf = [read_json(root / f"outputs/{kind}.json") for kind in ("ft", "cf")]
    assert ft["rule_count"] == cf["rule_count"] == 1
    assert ft["frozen_sha256"] == cf["frozen_sha256"] == metadata["frozen_sha256"]
    assert ft["rules"][0]["fourfold"] == [240, 160, 60, 540]
    assert ft["rules"][0]["control"]["fourfold"] == [4, 36, 6, 54]
    assert cf["rules"][0]["control"]["dominant_band"] == "0-7"
    assert cf["rules"][0]["control"]["dominant_share"] == 0
    for kind, result in (("ft", ft), ("cf", cf)):
        assert result["control"]["population_n"] == 100 and result["control"]["stable_rules"] == 0
        with (root / f"outputs/{kind}.csv").open(newline="") as stream:
            row = next(csv.DictReader(stream))
        assert row["run_id"] == run_id and row["stable_thresholds"] == "False"
        assert json.loads(row["control"]) == result["rules"][0]["control"]
    assert not (root / ".cache/run.lock").exists()
    assert not list(archive.glob(".work-*"))


def test_two_runs_have_unique_ids_and_preserve_first_archive(pipeline_project):
    root = pipeline_project
    first = pipeline.run_pipeline(root, no_documents=True)
    archive = root / "outputs/runs" / first["run_id"]
    before = {path.name: sha256_file(path) for path in archive.iterdir() if path.is_file()}
    original = read_json(root / "outputs/ft.json")
    second = pipeline.run_pipeline(root, no_documents=True)
    assert first["run_id"] != second["run_id"]
    assert {path.name: sha256_file(path) for path in archive.iterdir() if path.is_file()} == before
    repeated = read_json(root / "outputs/ft.json")
    for previous, current in zip(original["rules"], repeated["rules"]):
        previous, current = deepcopy(previous), deepcopy(current)
        previous.pop("run_id"), current.pop("run_id")
        assert previous == current


def test_miner_failure_keeps_previous_complete_outputs(pipeline_project, monkeypatch):
    root = pipeline_project
    previous = pipeline.run_pipeline(root, no_documents=True)
    before = output_snapshot(root)

    def fail(stage):
        raise ValueError("CF selhal")

    monkeypatch.setattr(pipeline, "run_cf", fail)
    with pytest.raises(ValueError, match="CF selhal"):
        pipeline.run_pipeline(root, no_documents=True)
    assert output_snapshot(root) == before
    assert read_json(root / "outputs/metadata.json")["run_id"] == previous["run_id"]
    failed = last_failed(root)
    assert failed["phase"] == "mining" and failed["error"]["type"] == "ValueError"
    assert failed["run_id"] != previous["run_id"] and not failed["notebook_executed"]
    assert not (root / ".cache/run.lock").exists()


def test_publication_failure_rolls_back_all_prepared_data_and_results(pipeline_project, monkeypatch):
    root = pipeline_project
    pipeline.run_pipeline(root, no_documents=True)
    before = output_snapshot(root)
    replace = pipeline._replace
    failed_once = False

    def fail_once(source_path, destination):
        nonlocal failed_once
        if not failed_once and destination == root / "outputs/cf.json":
            failed_once = True
            raise OSError("Kontrolovaná chyba publikace")
        replace(source_path, destination)

    monkeypatch.setattr(pipeline, "_replace", fail_once)
    with pytest.raises(ValueError, match="chyba publikace"):
        pipeline.run_pipeline(root, no_documents=True)
    assert failed_once and output_snapshot(root) == before
    assert last_failed(root)["phase"] == "publication"


def test_changed_frozen_file_stops_before_control_and_preserves_snapshot(pipeline_project, monkeypatch):
    root = pipeline_project
    mine = pipeline.run_ft

    def mutate(stage):
        result = mine(stage)
        frozen = read_json(stage / "outputs/frozen.json")
        frozen["config"]["ft"]["quantifiers"]["conf"] = .99
        write_json(stage / "outputs/frozen.json", frozen)
        return result

    def forbidden(*args, **kwargs):
        pytest.fail("Kontrola se nesmí spustit po změně zmrazených parametrů")

    monkeypatch.setattr(pipeline, "run_ft", mutate)
    monkeypatch.setattr(pipeline, "evaluate_control", forbidden)
    with pytest.raises(ValueError, match="Zmrazené"):
        pipeline.run_pipeline(root, no_documents=True)
    failed = last_failed(root)
    archive = root / "outputs/runs" / failed["run_id"]
    assert failed["phase"] == "control"
    assert sha256_file(archive / "frozen.json") == failed["frozen_sha256"]
    assert read_json(archive / "changed-frozen.json")["config"]["ft"]["quantifiers"]["conf"] == .99
    assert not (root / "outputs/metadata.json").exists()


def test_generated_unexecuted_notebook_cannot_complete_pipeline(pipeline_project, monkeypatch):
    root = pipeline_project

    def unexecuted(stage):
        path = stage / "notebooks/analysis.ipynb"
        path.parent.mkdir()
        nbformat.write(nbformat.v4.new_notebook(cells=[nbformat.v4.new_code_cell("1+1")]), path)
        return {"code_cells": 1, "figures": 0}

    monkeypatch.setattr(pipeline, "execute_notebook", unexecuted)
    with pytest.raises(ValueError, match="Notebook není"):
        pipeline.run_pipeline(root)
    failed = last_failed(root)
    assert failed["phase"] == "notebook" and failed["notebook_executed"] is False
    assert not (root / "notebooks/analysis.ipynb").exists()
    assert not (root / "outputs/metadata.json").exists()


def test_split_fraction_is_applied_during_preparation_and_empty_control_is_honest(pipeline_project):
    root = pipeline_project
    path = root / "config/analysis.yaml"
    config = yaml.safe_load(path.read_text())
    config["split_fraction"] = 1.0
    path.write_text(yaml.safe_dump(config))
    metadata = pipeline.run_pipeline(root, no_documents=True)
    assert metadata["cutoff"] == "2018-02-01"
    for kind in ("ft", "cf"):
        result = read_json(root / f"outputs/{kind}.json")
        assert result["population_n"] == 1100
        assert result["control"]["status"] == "unavailable"
        assert result["control"]["stable_rules"] is None
        for rule in result["rules"]:
            assert rule["control"]["reason"] and rule["control"]["stable_thresholds"] is None
            assert "fourfold" not in rule["control"] and "histogram" not in rule["control"]


def test_existing_run_lock_is_not_removed_or_overwritten(pipeline_project):
    root = pipeline_project
    lock = root / ".cache/run.lock"
    lock.parent.mkdir()
    lock.write_text("another process")
    with pytest.raises(ValueError, match="zámek"):
        pipeline.run_pipeline(root, no_documents=True)
    assert lock.read_text() == "another process"
    assert not (root / "outputs/runs").exists()


def test_failed_rollback_retains_original_files_in_backup(tmp_path, monkeypatch):
    (tmp_path / ".cache").mkdir()
    staging = tmp_path / "staging"
    staging.mkdir()
    (tmp_path / "result.json").write_text("original")
    (staging / "result.json").write_text("new")
    replace = pipeline._replace

    def fail_publish_and_restore(source_path, destination):
        if destination == tmp_path / "result.json":
            raise OSError("Cíl není zapisovatelný")
        replace(source_path, destination)

    monkeypatch.setattr(pipeline, "_replace", fail_publish_and_restore)
    with pytest.raises(OSError, match="původní soubory zůstávají"):
        pipeline._publish(tmp_path, staging, ["result.json"])
    backups = list((tmp_path / ".cache").glob(".publish-*/result.json"))
    assert len(backups) == 1 and backups[0].read_text() == "original"
    assert (staging / "result.json").read_text() == "new"


def test_backup_cleanup_failure_keeps_published_run_complete(pipeline_project, monkeypatch, caplog):
    root = pipeline_project
    first = pipeline.run_pipeline(root, no_documents=True)
    rmtree = pipeline.shutil.rmtree

    def fail_backup_cleanup(path, *args, **kwargs):
        if Path(path).name.startswith(".publish-"):
            raise PermissionError("Zálohu nelze odstranit")
        return rmtree(path, *args, **kwargs)

    monkeypatch.setattr(pipeline.shutil, "rmtree", fail_backup_cleanup)
    second = pipeline.run_pipeline(root, no_documents=True)
    assert second["run_id"] != first["run_id"]
    assert second["status"] == "complete" and second["error"] is None
    assert read_json(root / "outputs/metadata.json") == second
    assert read_json(root / "outputs/runs" / second["run_id"] / "metadata.json") == second
    for name, expected in second["artifact_sha256"].items():
        assert sha256_file(root / name) == expected
    backups = list((root / ".cache").glob(".publish-*"))
    assert len(backups) == 1
    assert read_json(backups[0] / "outputs/metadata.json") == first
    assert str(backups[0]) in caplog.text and "Zálohu nelze odstranit" in caplog.text


def test_cleanup_failure_after_rollback_preserves_original_error(tmp_path, monkeypatch, caplog):
    (tmp_path / ".cache").mkdir()
    staging = tmp_path / "staging"
    staging.mkdir()
    (tmp_path / "result.json").write_text("original")
    (staging / "result.json").write_text("new")
    replace = pipeline._replace
    rmtree = pipeline.shutil.rmtree

    def fail_publication(source_path, destination):
        if source_path == staging / "result.json":
            raise OSError("Původní chyba publikace")
        replace(source_path, destination)

    def fail_cleanup(path, *args, **kwargs):
        if Path(path).name.startswith(".publish-"):
            raise PermissionError("Chyba úklidu")
        return rmtree(path, *args, **kwargs)

    monkeypatch.setattr(pipeline, "_replace", fail_publication)
    monkeypatch.setattr(pipeline.shutil, "rmtree", fail_cleanup)
    with pytest.raises(OSError, match="Původní chyba publikace"):
        pipeline._publish(tmp_path, staging, ["result.json"])
    assert (tmp_path / "result.json").read_text() == "original"
    assert "Chyba úklidu" in caplog.text


def _completed_notebook(client, **kwargs):
    # Test publikace používá potvrzený výsledek klienta; skutečný kernel se ověřuje samostatně.
    for index, cell in enumerate(client.nb.cells, start=1):
        if cell.cell_type == "code":
            cell.execution_count = index


@pytest.mark.parametrize("command", ["import", "prepare", "mine-ft", "mine-cf", "notebook"])
def test_partial_command_invalidates_active_manifest_and_preserves_archive(pipeline_project, monkeypatch, command):
    root = pipeline_project
    previous = pipeline.run_pipeline(root, no_documents=True)
    archive = root / "outputs/runs" / previous["run_id"]
    archived = {path.name: sha256_file(path) for path in archive.iterdir() if path.is_file()}
    monkeypatch.setattr(notebook_module.NotebookClient, "execute", _completed_notebook)
    assert main([command, "--root", str(root)]) == 0
    active = read_json(root / "outputs/metadata.json")
    assert active["status"] == "invalidated" and active["run_id"] == previous["run_id"]
    assert active["invalidated_by"] == command and active["invalidated_utc"]
    assert {path.name: sha256_file(path) for path in archive.iterdir() if path.is_file()} == archived
    assert any(sha256_file(root / name) != expected for name, expected in active["artifact_sha256"].items())
    restored = pipeline.run_pipeline(root, no_documents=True)
    assert restored["status"] == "complete" and restored["run_id"] != previous["run_id"]
    assert "invalidated_by" not in restored and "invalidated_utc" not in restored
    assert read_json(root / "outputs/metadata.json") == restored
    for name, expected in restored["artifact_sha256"].items():
        assert sha256_file(root / name) == expected


@pytest.mark.parametrize("command", ["import", "prepare", "mine-ft", "mine-cf", "notebook"])
def test_partial_commands_obey_shared_run_lock(pipeline_project, command):
    root = pipeline_project
    previous = pipeline.run_pipeline(root, no_documents=True)
    before = output_snapshot(root)
    lock = root / ".cache/run.lock"
    lock.write_text("another process")
    with pytest.raises(SystemExit) as error:
        main([command, "--root", str(root)])
    assert error.value.code == 1 and lock.read_text() == "another process"
    assert output_snapshot(root) == before
    assert read_json(root / "outputs/metadata.json") == previous


@pytest.mark.parametrize("command", ["import", "prepare", "mine-ft", "mine-cf", "notebook"])
def test_failed_invalidation_prevents_partial_publication(pipeline_project, monkeypatch, command):
    root = pipeline_project
    pipeline.run_pipeline(root, no_documents=True)
    before = output_snapshot(root)

    def fail_invalidation(path, value):
        raise PermissionError("Metadata nejsou zapisovatelná")

    monkeypatch.setattr(state, "write_json", fail_invalidation)
    monkeypatch.setattr(notebook_module.NotebookClient, "execute", _completed_notebook)
    with pytest.raises(SystemExit) as error:
        main([command, "--root", str(root)])
    assert error.value.code == 1 and output_snapshot(root) == before
    assert not (root / "notebooks/analysis.ipynb").exists()


def test_failed_partial_mining_keeps_active_run_valid(pipeline_project, monkeypatch):
    root = pipeline_project
    pipeline.run_pipeline(root, no_documents=True)
    before = output_snapshot(root)

    def fail(*args, **kwargs):
        raise ValueError("Výpočet mineru selhal")

    monkeypatch.setattr("olist_project.mining.mine_4ft", fail)
    with pytest.raises(SystemExit):
        main(["mine-ft", "--root", str(root)])
    assert output_snapshot(root) == before


def test_manual_notebook_cells_do_not_overwrite_active_outputs(pipeline_project, monkeypatch):
    from IPython.display import Image
    root = pipeline_project
    pipeline.run_pipeline(root, no_documents=True)
    before = output_snapshot(root)
    notebook = notebook_module.build_notebook("ZZ")
    monkeypatch.chdir(root)
    images = []

    def display(*values, **kwargs):
        images.extend(value for value in values if isinstance(value, Image))

    monkeypatch.setattr("IPython.display.display", display)
    namespace = {"__name__": "__main__"}
    for cell in notebook.cells:
        if cell.cell_type == "code":
            exec(cell.source, namespace)
    assert namespace["exploration_counts"]["orders_n"] == 0
    assert len(images) == 2 and all(value._repr_png_() for value in images)
    assert output_snapshot(root) == before


def test_empty_mining_results_replace_previous_cf_figure(pipeline_project):
    from PIL import Image
    root = pipeline_project
    pipeline.run_pipeline(root, no_documents=True)
    previous = sha256_file(root / "figures/cf_histogram.png")
    config_path = root / "config/analysis.yaml"
    config = yaml.safe_load(config_path.read_text())
    config["ft"]["quantifiers"]["Base"] = 100000
    config["cf"]["quantifiers"]["Base"] = 100000
    config_path.write_text(yaml.safe_dump(config))
    metadata = pipeline.run_pipeline(root, no_documents=True)
    presentation = read_presentation(root)
    assert presentation["ft"] == presentation["cf"] == []
    assert presentation["totals"]["ft_rules"] == presentation["totals"]["cf_rules"] == 0
    assert sha256_file(root / "figures/cf_histogram.png") != previous
    for path in FIGURE_PATHS:
        with Image.open(root / path) as image:
            assert image.info["run_id"] == metadata["run_id"]
            assert image.width >= 1000 and image.height >= 400


@pytest.mark.parametrize("path", ["outputs/ft.json", "data/processed/orders_categorized.csv", "figures/cf_histogram.png"])
def test_changed_presentation_inputs_or_figures_are_rejected(pipeline_project, path):
    root = pipeline_project
    pipeline.run_pipeline(root, no_documents=True)
    with (root / path).open("ab") as stream:
        stream.write(b"\n")
    with pytest.raises(ValueError, match="se změnily"):
        read_presentation(root)


def test_notebook_with_missing_presentation_proof_cannot_complete_run(pipeline_project, monkeypatch):
    def missing_proof(stage):
        notebook = nbformat.v4.new_notebook(cells=[nbformat.v4.new_code_cell("1+1", execution_count=1)])
        target = stage / "notebooks/analysis.ipynb"
        target.parent.mkdir()
        nbformat.write(notebook, target)
        return {"code_cells": 1, "figures": 0}
    monkeypatch.setattr(pipeline, "execute_notebook", missing_proof)
    with pytest.raises(ValueError, match="příklady aktuálního"):
        pipeline.run_pipeline(pipeline_project)
    assert last_failed(pipeline_project)["phase"] == "notebook"
    assert not (pipeline_project / "outputs/metadata.json").exists()


def test_partial_mining_cannot_leave_presentation_available_as_current(pipeline_project):
    root = pipeline_project
    pipeline.run_pipeline(root, no_documents=True)
    assert read_presentation(root)["ft"]
    assert main(["mine-ft", "--root", str(root)]) == 0
    with pytest.raises(ValueError, match="platná aktivní metadata"):
        read_presentation(root)
