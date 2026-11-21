import pytest

from olist_project.io import read_json, write_json


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity", "1e999"])
def test_read_rejects_nonfinite_json(tmp_path, value):
    path = tmp_path / "invalid.json"
    path.write_text('{"value": ' + value + '}', encoding="utf-8")
    with pytest.raises(ValueError):
        read_json(path)


def test_failed_json_serialization_preserves_existing_file(tmp_path):
    path = tmp_path / "audit.json"
    write_json(path, {"value": 1})
    with pytest.raises(ValueError):
        write_json(path, {"value": float("nan")})
    assert read_json(path) == {"value": 1}
