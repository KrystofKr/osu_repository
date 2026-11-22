from pathlib import Path

import nbformat
import pytest

from olist_project.analytical import prepare_dataset
from olist_project.cli import main
from olist_project.notebook import execute_notebook


def test_missing_preparation_fails_before_creating_notebook(tmp_path, capsys):
    with pytest.raises(SystemExit) as error:
        main(["notebook", "--root", str(tmp_path)])
    assert error.value.code == 1
    assert "Nejprve spusťte olist-guha prepare" in capsys.readouterr().err
    assert not (tmp_path / "notebooks/analysis.ipynb").exists()


def test_failed_execution_preserves_previous_completed_notebook(dataset, monkeypatch):
    prepare_dataset(dataset)
    target = dataset / "notebooks/analysis.ipynb"
    target.parent.mkdir()
    target.write_text("previous completed notebook", encoding="utf-8")

    def fail(*args, **kwargs):
        raise RuntimeError("Kontrolovaná chyba buňky")

    monkeypatch.setattr("olist_project.notebook.NotebookClient.execute", fail)
    with pytest.raises(ValueError, match="Notebook nebyl dokončen"):
        execute_notebook(dataset)
    assert target.read_text() == "previous completed notebook"
    failed = nbformat.read(dataset / ".notebook-runtime/failed-analysis.ipynb", as_version=4)
    assert any(cell.cell_type == "code" and cell.execution_count is None for cell in failed.cells)


def test_generated_but_unexecuted_notebook_is_not_published(dataset, monkeypatch):
    prepare_dataset(dataset)
    monkeypatch.setattr("olist_project.notebook.NotebookClient.execute", lambda *args, **kwargs: None)
    with pytest.raises(ValueError, match="provedené všechny"):
        execute_notebook(dataset, output=Path("notebooks/analysis.ipynb"))
    assert not (dataset / "notebooks/analysis.ipynb").exists()
