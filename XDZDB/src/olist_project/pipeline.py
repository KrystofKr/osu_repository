"""Společný běh přípravy, dobývání a kontroly se zmrazenými parametry."""

from datetime import UTC, datetime
from importlib.metadata import version
import logging
from pathlib import Path
import platform
import shutil
from tempfile import TemporaryDirectory, mkdtemp
from uuid import uuid4

import nbformat

from .analytical import prepare_dataset
from .diagnostics import review_filter_diagnostics
from .evaluate import evaluate_control
from .export import FIGURE_PATHS, PRESENTATION_INPUTS, build_presentation, presentation_identity, save_figures
from .features import read_categorized_csv
from .io import read_json, sha256_file, write_json
from .mining import load_analysis_config, read_population, run_cf, run_ft, write_cf_csv, write_ft_csv
from .notebook import execute_notebook
from .source import verify_sources
from .state import project_lock


DATA_PATHS = ["data/olist.sqlite", *[
    f"data/processed/{name}.csv"
    for name in ("orders", "orders_categorized", "P_delivery", "P_review", "P_review_after_delivery")
]]
OUTPUT_NAMES = ("quality.json", "categories.json", "diagnostics.json", "frozen.json",
                "ft.json", "ft.csv", "ft.log", "cf.json", "cf.csv", "cf.log", "cleverminer.log", "presentation.json")


def _now() -> str:
    return datetime.now(UTC).isoformat()


def code_hashes() -> dict[str, str]:
    package = Path(__file__).resolve().parent
    files = {f"src/olist_project/{path.relative_to(package).as_posix()}": path
             for path in sorted(package.rglob("*.py"))}
    for name in ("pyproject.toml", "requirements.lock"):
        path = package.parent.parent / name
        if path.is_file():
            files[name] = path
    return {name: sha256_file(path) for name, path in files.items()}


def _replace(source: Path, destination: Path) -> None:
    source.replace(destination)


def _discard_backup(backup: Path) -> None:
    # Úklid po dokončené publikaci ani obnově nemění výsledek transakce.
    try:
        shutil.rmtree(backup)
    except OSError as error:
        logging.getLogger(__name__).warning("Zálohu publikace se nepodařilo odstranit: %s; %s", backup, error)


def _publish(root: Path, staging: Path, paths: list[str]) -> None:
    for name in paths:
        target = root / name
        if target.is_symlink() or (target.exists() and not target.is_file()):
            raise ValueError(f"Cíl publikace není běžný soubor: {name}")
    backup = Path(mkdtemp(prefix=".publish-", dir=root / ".cache"))
    replaced, saved = [], []
    try:
        for name in paths:
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                old = backup / name
                old.parent.mkdir(parents=True, exist_ok=True)
                _replace(target, old)
                saved.append(name)
            _replace(staging / name, target)
            replaced.append(name)
    except BaseException:
        try:
            for name in reversed(replaced):
                (root / name).unlink(missing_ok=True)
            for name in reversed(saved):
                _replace(backup / name, root / name)
        except BaseException as error:
            raise OSError(f"Obnovení publikace se nezdařilo; původní soubory zůstávají v {backup}.") from error
        _discard_backup(backup)
        raise
    _discard_backup(backup)


def _archive(staging: Path, destination: Path) -> None:
    outputs = staging / "outputs"
    if outputs.is_dir():
        for path in outputs.iterdir():
            if path.is_file() and path.name != "metadata.json":
                if path.name == "frozen.json" and (destination / path.name).is_file():
                    if sha256_file(path) != sha256_file(destination / path.name):
                        shutil.copy2(path, destination / "changed-frozen.json")
                    continue
                shutil.copy2(path, destination / path.name)
    for name in FIGURE_PATHS:
        if (staging / name).is_file():
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(staging / name, target)
    for source, name in (("config/analysis.yaml", "analysis.yaml"), ("data/raw/source.json", "source.json"),
                         ("notebooks/analysis.ipynb", "analysis.ipynb"),
                         (".notebook-runtime/failed-analysis.ipynb", "failed-analysis.ipynb"),
                         (".cache/ft-failed.log", "ft-failed.log"), (".cache/cf-failed.log", "cf-failed.log")):
        if (staging / source).is_file():
            shutil.copy2(staging / source, destination / name)


def run_pipeline(root: Path, config_path: Path | None = None, *, no_documents: bool = False) -> dict:
    root = root.resolve()
    config_path = root / (config_path if config_path is not None else Path("config/analysis.yaml"))
    with project_lock(root):
        run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "-" + uuid4().hex[:8]
        archive = root / "outputs/runs" / run_id
        archive.mkdir(parents=True, exist_ok=False)
        metadata = {
            "run_id": run_id, "status": "running", "phase": "inputs", "started_utc": _now(),
            "completed_utc": None, "error": None, "documents_requested": not no_documents,
            "notebook_executed": False, "notebook": None,
            "versions": {"python": platform.python_version(), **{
                name: version(name) for name in ("cleverminer", "pandas", "numpy", "nbformat", "nbclient")}},
        }
        write_json(archive / "metadata.json", metadata)
        with TemporaryDirectory(prefix=".work-", dir=archive) as temporary:
            staging = Path(temporary)
            try:
                config = load_analysis_config(config_path)
                if "cf" not in config:
                    raise ValueError("Společný běh vyžaduje konfiguraci obou úloh ft a cf.")
                source = verify_sources(root / "data/raw")
                source_paths = ["data/raw/source.json", *[f"data/raw/{name}" for name in source["files"]]]
                metadata.update({"config": config, "config_sha256": sha256_file(config_path),
                                 "source_sha256": {name: sha256_file(root / name) for name in source_paths},
                                 "code_sha256": code_hashes()})
                for name in source_paths:
                    destination = staging / name
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(root / name, destination)
                (staging / "config").mkdir()
                shutil.copy2(config_path, staging / "config/analysis.yaml")
                metadata["phase"] = "preparation"
                write_json(archive / "metadata.json", metadata)
                prepare_dataset(staging, split_fraction=config["split_fraction"])
                for name in ("quality.json", "categories.json"):
                    value = read_json(staging / "outputs" / name)
                    write_json(staging / "outputs" / name, {**value, "run_id": run_id})
                categories = read_json(staging / "outputs/categories.json")
                prepared_hashes = {name: sha256_file(staging / name) for name in DATA_PATHS}
                frozen = {"run_id": run_id, "config": config, "categories": categories,
                          "prepared_sha256": prepared_hashes, "code_sha256": metadata["code_sha256"]}
                write_json(staging / "outputs/frozen.json", frozen)
                shutil.copy2(staging / "outputs/frozen.json", archive / "frozen.json")
                frozen_sha256 = sha256_file(archive / "frozen.json")
                metadata.update({"frozen_sha256": frozen_sha256, "counts": categories["counts"],
                                 "cutoff": categories["cutoff"], "phase": "mining"})
                write_json(archive / "metadata.json", metadata)
                results = {"ft": run_ft(staging), "cf": run_cf(staging)}
                metadata["phase"] = "control"
                write_json(archive / "metadata.json", metadata)

                def check_frozen():
                    if (sha256_file(archive / "frozen.json") != frozen_sha256
                            or sha256_file(staging / "outputs/frozen.json") != frozen_sha256
                            or read_json(staging / "outputs/categories.json") != categories
                            or load_analysis_config(staging / "config/analysis.yaml") != config):
                        raise ValueError("Zmrazené parametry se během běhu změnily.")

                check_frozen()
                for kind in ("ft", "cf"):
                    task = config[kind]
                    population = config["population"] if kind == "ft" else task["population"]
                    target = task["target"]["name"] if kind == "ft" else task["target"]
                    frame = read_population(staging, config, categories, population=population,
                                            attributes=task["attributes"], target=target)
                    control = frame.loc[frame.cohort.eq("control")].copy()
                    results[kind] = evaluate_control(results[kind], control, task, config["epsilon"], kind=kind)
                    results[kind].update({"run_id": run_id, "frozen_sha256": frozen_sha256})
                    for rule in results[kind]["rules"]:
                        rule["run_id"] = run_id
                    write_json(staging / f"outputs/{kind}.json", results[kind])
                    writer = write_ft_csv if kind == "ft" else write_cf_csv
                    writer(staging / f"outputs/{kind}.csv", results[kind]["rules"])
                check_frozen()
                orders = read_categorized_csv(staging / "data/processed/orders_categorized.csv")
                diagnostics = review_filter_diagnostics(orders, categories["categories"]["delay_band"])
                write_json(staging / "outputs/diagnostics.json", {**diagnostics, "run_id": run_id})
                combined_log = "run_id=" + run_id + "\n" + "\n".join(
                    f"{kind}\n" + (staging / f"outputs/{kind}.log").read_text(encoding="utf-8") for kind in ("ft", "cf"))
                (staging / "outputs/cleverminer.log").write_text(combined_log, encoding="utf-8")
                metadata["phase"] = "presentation"
                write_json(archive / "metadata.json", metadata)
                presentation = build_presentation(orders, categories, read_json(staging / "outputs/quality.json"),
                                                  results["ft"], results["cf"])
                presentation["input_sha256"] = {name: sha256_file(staging / name) for name in PRESENTATION_INPUTS}
                presentation["figures"] = save_figures(staging, presentation)
                write_json(staging / "outputs/presentation.json", presentation)
                paths = [*DATA_PATHS, *[f"outputs/{name}" for name in OUTPUT_NAMES], *FIGURE_PATHS]
                if not no_documents:
                    metadata["phase"] = "notebook"
                    write_json(archive / "metadata.json", metadata)
                    executed = execute_notebook(staging)
                    notebook_path = staging / "notebooks/analysis.ipynb"
                    notebook = nbformat.read(notebook_path, as_version=4)
                    code_cells = [cell for cell in notebook.cells if cell.cell_type == "code"]
                    figures = sum("image/png" in item.get("data", {}) for cell in code_cells for item in cell.outputs)
                    if (not code_cells or any(cell.execution_count is None or any(item.output_type == "error" for item in cell.outputs)
                                              for cell in code_cells)
                            or executed["code_cells"] != len(code_cells) or executed["figures"] != figures):
                        raise ValueError("Notebook není prokazatelně dokončený a provedený.")
                    proofs = [item["data"]["application/json"] for cell in code_cells if cell.id == "mining-results"
                              for item in cell.outputs if "application/json" in item.get("data", {})]
                    if proofs != [presentation_identity(presentation)]:
                        raise ValueError("Notebook neobsahuje příklady aktuálního společného běhu.")
                    notebook.metadata["olist_project"] = {"run_id": run_id, "frozen_sha256": frozen_sha256}
                    nbformat.write(notebook, notebook_path)
                    if read_json(staging / "outputs/diagnostics.json") != diagnostics:
                        raise ValueError("Diagnostika notebooku neodpovídá společnému běhu.")
                    write_json(staging / "outputs/diagnostics.json", {**diagnostics, "run_id": run_id})
                    metadata.update({"notebook_executed": True, "notebook": {
                        "path": "notebooks/analysis.ipynb", "code_cells": executed["code_cells"], "figures": executed["figures"]}})
                    paths.append("notebooks/analysis.ipynb")
                check_frozen()
                if (sha256_file(config_path) != metadata["config_sha256"] or code_hashes() != metadata["code_sha256"]
                        or any(sha256_file(root / name) != expected for name, expected in metadata["source_sha256"].items())
                        or any(sha256_file(staging / name) != expected for name, expected in prepared_hashes.items())):
                    raise ValueError("Vstupy nebo zdrojový kód se během běhu změnily.")
                metadata.update({"phase": "publication", "status": "complete", "completed_utc": _now(),
                                 "artifact_sha256": {name: sha256_file(staging / name) for name in paths},
                                 "results": {kind: {key: value for key, value in result.items()
                                                    if key in ("rule_count", "verified_rule_count", "selected_count", "control")}
                                             for kind, result in results.items()}})
                write_json(staging / "outputs/metadata.json", metadata)
                _archive(staging, archive)
                write_json(archive / "metadata.json", metadata)
                # Metadata se zveřejní poslední; při chybě se vrátí všechny původní soubory.
                _publish(root, staging, [*paths, "outputs/metadata.json"])
                return metadata
            except BaseException as error:
                metadata.update({"status": "failed", "completed_utc": _now(),
                                 "error": {"type": type(error).__name__, "message": str(error) or type(error).__name__}})
                try:
                    _archive(staging, archive)
                except Exception as archive_error:
                    metadata["archive_error"] = str(archive_error)
                write_json(archive / "metadata.json", metadata)
                if not isinstance(error, Exception):
                    raise
                raise ValueError(f"Běh {run_id} selhal ve fázi {metadata['phase']}: {error}; podrobnosti outputs/runs/{run_id}/metadata.json") from error
