import pytest

from olist_project.cli import main


def test_import_command_with_root_after_subcommand(dataset, capsys):
    assert main(["import", "--root", str(dataset)]) == 0
    assert "Ověřeno 6 vazeb" in capsys.readouterr().out


def test_import_command_with_root_before_subcommand(dataset, capsys):
    assert main(["--root", str(dataset), "import"]) == 0
    assert "orders: 2 řádků" in capsys.readouterr().out


def test_failed_import_has_clear_error_and_nonzero_exit(tmp_path, capsys):
    with pytest.raises(SystemExit) as error:
        main(["import", "--root", str(tmp_path)])
    assert error.value.code == 1
    assert "Chyba:" in capsys.readouterr().err
    assert not (tmp_path / "data" / "olist.sqlite").exists()
