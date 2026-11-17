"""Portable, hash-checked provenance of the fixed XLLMA vocabulary."""
import csv
import hashlib
import json
from pathlib import Path

SOURCE_FILES = ("category_dictionary.csv", "main_category_dictionary.csv", "category_mapping.csv", "catalog_inventory.json")


def csv_rows(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=";"))


def load_legacy_sources(source_dir):
    root = Path(source_dir)/"xllma"
    manifest = json.loads((root/"manifest.json").read_text(encoding="utf-8"))
    if set(manifest["files"]) != set(SOURCE_FILES):
        raise ValueError("incomplete XLLMA source manifest")
    for name, expected in manifest["files"].items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"XLLMA source hash mismatch: {name}")
    return {
        "manifest": manifest,
        "categories": csv_rows(root/"category_dictionary.csv"),
        "groups": csv_rows(root/"main_category_dictionary.csv"),
        "mapping": csv_rows(root/"category_mapping.csv"),
        "catalog_inventory": json.loads((root/"catalog_inventory.json").read_text(encoding="utf-8")),
    }


def validate_source_fidelity(taxonomy, decisions, legacy):
    original = {r["Kod kategorie"]: (r["Kategorie"], r["Kod hlavni kategorie"]) for r in legacy["categories"]}
    current = {r["id"]: (r["name"], r["group_id"]) for r in taxonomy["categories"]}
    groups = {r["Kod hlavni kategorie"]: r["Hlavni kategorie"] for r in legacy["groups"]}
    if len(original) != 89 or len(groups) != 15 or current != original:
        raise ValueError("taxonomy differs from the 89-category XLLMA vocabulary")
    if {g["id"]: g["name"] for g in taxonomy["groups"]} != groups:
        raise ValueError("main groups differ from XLLMA")
    for row in legacy["mapping"]:
        if original.get(row["Kod kategorie"]) != (row["Kategorie"], row["Kod hlavni kategorie"]):
            raise ValueError("inconsistent XLLMA alias mapping")
    retained = decisions.get("retained_category_ids", [])
    if len(retained) != len(original) or set(retained) != set(original):
        raise ValueError("unrecorded taxonomy selection")
    if any(decisions.get(name) != [] for name in ("merged_category_ids", "removed_category_ids", "renamed_category_ids")):
        raise ValueError("this revision preserves the complete original vocabulary")
    roles = {c["id"]: c["synthetic_role"] for c in taxonomy["categories"]}
    expected = {code: "annotation_only" if code == "K039" else "outside_synthetic_scope" if code == "K047" else "candidate" for code in original}
    if roles != expected:
        raise ValueError("unsupported or unrecorded category scope decision")
