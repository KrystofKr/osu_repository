"""Připraví ověřený export Olistu pro import v prepare.py.

Notebook a run.py mohou použít stažený nebo místní ZIP. Modul ověří jeho
obsah a uloží zdrojové CSV a manifest do data/raw. Funkce pro zápis JSON
používají také run.py, notebook a report.py k ukládání stavů a výsledků.
"""

from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import Any
from urllib.request import Request, urlopen
from zipfile import ZipFile


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_json(path: Path) -> Any:
    """Načte JSON a odmítne hodnoty, které by rozbily výpočty a exporty."""
    def reject_constant(value: str) -> None:
        raise ValueError(f"Nepovolená JSON hodnota: {value}")

    def finite_float(value: str) -> float:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"JSON číslo není konečné: {value}")
        return number

    return json.loads(
        path.read_text(encoding="utf-8"),
        parse_constant=reject_constant,
        parse_float=finite_float,
    )


def write_json(path: Path, value: Any) -> None:
    """Zapíše JSON do dočasného souboru a atomicky nahradí cíl."""
    text = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(text + "\n")
            stream.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


# Pevná verze a očekávané hashe vážou všechny běhy ke stejnému vstupnímu exportu.
DATASET_PAGE = "https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce"
DOWNLOAD_URL = (
    "https://www.kaggle.com/api/v1/datasets/download/olistbr/brazilian-ecommerce"
    "?datasetVersionNumber=2"
)
ARCHIVE_SHA256 = "967e41e04fc306fe604e2a693f488995a8b41e5047418f8a5c8e4abd6deca784"
SOURCE_FILES = {
    name: f"olist_{name}_dataset.csv"
    for name in (
        "orders", "customers", "order_items", "products", "sellers",
        "order_payments", "order_reviews",
    )
}
TRANSLATION_FILE = "product_category_name_translation.csv"
FILE_HASHES = {
    "olist_customers_dataset.csv": "983a422239e1712ded753b3bf9ecf47dc73f144d306029dcfa99e70a226883d2",
    "olist_order_items_dataset.csv": "0bc4d068c4fe38cbb01bd90e8746e3c613fe7b4baef75fab7b0e329701c3e279",
    "olist_order_payments_dataset.csv": "4f713964f2815dbbaa40b9488268c55aac3627bfce5aa96cf58d1f3616de3cc0",
    "olist_order_reviews_dataset.csv": "012b61c7593e34f51fa614efdf802b9c7056ce6aae5307ddb93236e7cfc797d7",
    "olist_orders_dataset.csv": "8df58ef3d2d7e9944010f7beecd9b75367f5588ec6e3c91cec19ae3345ef9ecf",
    "olist_products_dataset.csv": "3e6569628a17fbc75fd206ee357b59e20364b9afa90f5b6cd5b4d624c58aa9cc",
    "olist_sellers_dataset.csv": "1f643d2b950373b85735e7794b20986f528d7a000432e7c6f9bcbb44d0846a0e",
    TRANSLATION_FILE: "a81f0d1f27b27e7293f761bc79e3ce8f348ee39c4b3ed3e49bde38f478586278",
}


def verify_file(path: Path, expected: str) -> str:
    actual = sha256_file(path)
    if actual != expected:
        raise ValueError(f"Nesouhlasí SHA-256 souboru {path.name}: {actual}, očekáváno {expected}")
    return actual


def verify_sources(raw_dir: Path) -> dict:
    """Ověří verzi, povinné soubory a jejich SHA-256 před importem."""
    manifest = read_json(raw_dir / "source.json")
    if not isinstance(manifest, dict):
        raise ValueError("Manifest původu musí být JSON objekt.")
    if manifest.get("version") != 2 or manifest.get("archive_sha256") != ARCHIVE_SHA256:
        raise ValueError("Manifest neodpovídá zvolené verzi zdrojových dat Olist.")
    files = manifest.get("files")
    if not isinstance(files, dict) or not set(SOURCE_FILES.values()) <= files.keys():
        raise ValueError("Manifest neobsahuje všech sedm zdrojových tabulek.")
    if not files.keys() <= FILE_HASHES.keys():
        raise ValueError("Manifest obsahuje neočekávaný zdrojový soubor.")
    for filename, expected in files.items():
        if expected != FILE_HASHES[filename]:
            raise ValueError(f"Manifest obsahuje nesprávný hash: {filename}")
        verify_file(raw_dir / filename, expected)
    return manifest


def download_dataset(root: Path, archive_path: Path | None = None) -> dict:
    """Ověří ZIP, bezpečně rozbalí vybraná CSV a vrátí jejich manifest."""
    raw_dir = root / "data" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    archive = raw_dir / "olist-v1.zip"
    if archive.exists():
        verify_file(archive, ARCHIVE_SHA256)
        if archive_path is not None:
            verify_file(archive_path, ARCHIVE_SHA256)
    else:
        partial = archive.with_suffix(".zip.part")
        # Výhradní vytvoření chrání i nedokončené stažení jiného procesu.
        with partial.open("xb") as target:
            try:
                if archive_path is None:
                    request = Request(DOWNLOAD_URL, headers={"User-Agent": "olist-guha-project/0.1.0"})
                    with urlopen(request, timeout=60) as response:
                        shutil.copyfileobj(response, target, length=1024 * 1024)
                else:
                    with archive_path.open("rb") as source:
                        shutil.copyfileobj(source, target, length=1024 * 1024)
                target.close()
                verify_file(partial, ARCHIVE_SHA256)
                partial.replace(archive)
            finally:
                partial.unlink(missing_ok=True)

    manifest_path = raw_dir / "source.json"
    with TemporaryDirectory(prefix=".extract-", dir=raw_dir) as temporary:
        staging = Path(temporary)
        with ZipFile(archive) as zipped:
            # Kopírujeme jen přesně pojmenované vstupy a každý ověříme před uložením.
            members = zipped.namelist()
            for filename, expected in FILE_HASHES.items():
                if members.count(filename) != 1:
                    raise ValueError(f"Archiv musí obsahovat právě jeden soubor {filename}.")
                with zipped.open(filename) as source, (staging / filename).open("wb") as target:
                    shutil.copyfileobj(source, target, length=1024 * 1024)
                verify_file(staging / filename, expected)
                if (raw_dir / filename).exists():
                    verify_file(raw_dir / filename, expected)

        manifest = {
            "dataset": "Brazilian E-Commerce Public Dataset by Olist",
            "owner": "Olist",
            "dataset_page": DATASET_PAGE,
            "download_url": DOWNLOAD_URL,
            "version": 2,
            "license": "CC BY-NC-SA 4.0",
            "downloaded_utc": datetime.now(timezone.utc).isoformat(),
            "archive_sha256": ARCHIVE_SHA256,
            "files": dict(FILE_HASHES),
            "excluded": ["olist_geolocation_dataset.csv"],
        }
        if manifest_path.exists():
            existing = read_json(manifest_path)
            if not isinstance(existing, dict):
                raise ValueError("Existující source.json není JSON objekt. Nebyl přepsán.")
            if {k: v for k, v in existing.items() if k != "downloaded_utc"} != {
                k: v for k, v in manifest.items() if k != "downloaded_utc"
            }:
                raise ValueError("Existující source.json má jiný obsah. Nebyl přepsán.")
            manifest = existing
        # Zveřejníme pouze ověřené členy. Ostatní soubory archivu se neextrahují.
        for filename in FILE_HASHES:
            if not (raw_dir / filename).exists():
                (staging / filename).replace(raw_dir / filename)
        if not manifest_path.exists():
            write_json(manifest_path, manifest)
    return verify_sources(raw_dir)
