"""Ověří, že source.py poskytne modulu prepare.py konzistentní vstupní soubory.

Testy sestaví malý ZIP z conftest.py. Kontrolují jeho členy a hashe,
chování při neúplném stažení a zápis JSON při chybě serializace.
"""

from io import BytesIO
from urllib.error import URLError
from zipfile import ZipFile
import pytest
from olist import source
from olist.source import read_json, sha256_file, write_json
from olist.prepare import load_dataset
from olist.source import read_json, write_json


@pytest.fixture
def archive(tmp_path, raw_tables, monkeypatch):
    path = tmp_path / "input.zip"
    with ZipFile(path, "w") as zipped:
        hashes = {}
        for name, table in raw_tables.items():
            filename = source.SOURCE_FILES[name]
            content = table.to_csv(index=False).encode("utf-8")
            zipped.writestr(filename, content)
            temporary = tmp_path / filename
            temporary.write_bytes(content)
            hashes[filename] = sha256_file(temporary)
        translation = b"product_category_name,product_category_name_english\nNA,Example\n"
        zipped.writestr(source.TRANSLATION_FILE, translation)
        temporary = tmp_path / source.TRANSLATION_FILE
        temporary.write_bytes(translation)
        hashes[source.TRANSLATION_FILE] = sha256_file(temporary)
        zipped.writestr("olist_geolocation_dataset.csv", b"unused\n")
        zipped.writestr("../escaped.txt", b"unused\n")
    monkeypatch.setattr(source, "FILE_HASHES", hashes)
    monkeypatch.setattr(source, "ARCHIVE_SHA256", sha256_file(path))
    return path


def test_download_extracts_only_allowlisted_files_and_is_repeatable(tmp_path, archive, monkeypatch):
    root = tmp_path / "project"
    first = source.download_dataset(root, archive)
    raw_dir = root / "data" / "raw"
    assert source.verify_sources(raw_dir) == first
    assert len(first["files"]) == 8
    assert not (raw_dir / "olist_geolocation_dataset.csv").exists()
    assert not (root / "data" / "escaped.txt").exists()

    def no_network(*args, **kwargs):
        pytest.fail("Opakované stažení nesmí použít síť.")

    monkeypatch.setattr(source, "urlopen", no_network)
    assert source.download_dataset(root) == first
    audit = load_dataset(root).audit
    assert audit["optional_translation"]["rows"] == 1


def test_network_download_uses_verified_partial_then_publishes(tmp_path, archive, monkeypatch):
    root = tmp_path / "network"

    def opener(request, timeout):
        assert request.full_url == source.DOWNLOAD_URL
        assert (root / "data" / "raw" / "olist-v1.zip.part").exists()
        assert not (root / "data" / "raw" / "olist-v1.zip").exists()
        return BytesIO(archive.read_bytes())

    monkeypatch.setattr(source, "urlopen", opener)
    source.download_dataset(root)
    assert (root / "data" / "raw" / "olist-v1.zip").exists()
    assert not (root / "data" / "raw" / "olist-v1.zip.part").exists()


def test_failed_network_download_cleans_own_partial(tmp_path, monkeypatch):
    def unavailable(*args, **kwargs):
        raise URLError("offline")

    monkeypatch.setattr(source, "urlopen", unavailable)
    with pytest.raises(URLError):
        source.download_dataset(tmp_path)
    assert not (tmp_path / "data" / "raw" / "olist-v1.zip.part").exists()
    assert not (tmp_path / "data" / "raw" / "source.json").exists()


def test_existing_partial_is_preserved(tmp_path):
    partial = tmp_path / "data" / "raw" / "olist-v1.zip.part"
    partial.parent.mkdir(parents=True)
    partial.write_bytes(b"another download")
    with pytest.raises(FileExistsError):
        source.download_dataset(tmp_path)
    assert partial.read_bytes() == b"another download"


def test_wrong_archive_hash_rejected(tmp_path):
    wrong = tmp_path / "wrong.zip"
    wrong.write_bytes(b"not the dataset")
    root = tmp_path / "project"
    with pytest.raises(ValueError, match="SHA-256"):
        source.download_dataset(root, wrong)
    assert not (root / "data" / "raw" / "olist-v1.zip").exists()
    assert not (root / "data" / "raw" / "source.json").exists()


def test_different_existing_csv_preserved(tmp_path, archive):
    root = tmp_path / "project"
    raw_dir = root / "data" / "raw"
    raw_dir.mkdir(parents=True)
    existing = raw_dir / source.SOURCE_FILES["orders"]
    existing.write_bytes(b"own data")
    with pytest.raises(ValueError, match="SHA-256"):
        source.download_dataset(root, archive)
    assert existing.read_bytes() == b"own data"
    assert not (raw_dir / "source.json").exists()


def test_different_existing_manifest_preserved(tmp_path, archive):
    root = tmp_path / "project"
    raw_dir = root / "data" / "raw"
    raw_dir.mkdir(parents=True)
    write_json(raw_dir / "source.json", {"version": 99})
    with pytest.raises(ValueError, match="jiný obsah"):
        source.download_dataset(root, archive)
    assert read_json(raw_dir / "source.json") == {"version": 99}
    assert not (raw_dir / source.SOURCE_FILES["orders"]).exists()


def test_wrong_member_hash_rejected_before_extraction(tmp_path, archive, monkeypatch):
    monkeypatch.setitem(source.FILE_HASHES, source.SOURCE_FILES["orders"], "0" * 64)
    root = tmp_path / "project"
    with pytest.raises(ValueError, match="SHA-256"):
        source.download_dataset(root, archive)
    assert not (root / "data" / "raw" / "source.json").exists()
    assert not (root / "data" / "raw" / source.SOURCE_FILES["customers"]).exists()


def test_manifest_cannot_change_expected_hash(dataset):
    path = dataset / "data" / "raw" / "source.json"
    manifest = read_json(path)
    manifest["files"][source.SOURCE_FILES["orders"]] = "0" * 64
    write_json(path, manifest)
    with pytest.raises(ValueError, match="nesprávný hash"):
        source.verify_sources(path.parent)


def test_missing_archive_member_rejected(tmp_path, archive, monkeypatch):
    missing = tmp_path / "missing.zip"
    with ZipFile(archive) as original, ZipFile(missing, "w") as zipped:
        for info in original.infolist():
            if info.filename != source.SOURCE_FILES["orders"]:
                zipped.writestr(info.filename, original.read(info.filename))
    monkeypatch.setattr(source, "ARCHIVE_SHA256", sha256_file(missing))
    with pytest.raises(ValueError, match="právě jeden soubor"):
        source.download_dataset(tmp_path / "project", missing)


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
