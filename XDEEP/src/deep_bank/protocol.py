"""Load and validate the development protocol without opening any real data."""
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import unicodedata

from .contracts import INPUT_FIELDS
from .preprocessing import PATTERNS
from .taxonomy import SOURCE_FILES, load_legacy_sources, validate_source_fidelity

CONFIG_FILES = ("taxonomy.json", "taxonomy_decisions.json", "splits.json", "preprocessing.json", "generator.json")
CONDITIONS = {
    "train": ("train", "train"),
    "validation_joint": ("validation", "validation"),
    "test_main": ("train", "train"),
    "test_new_merchants": ("test", "train"),
    "test_new_templates": ("train", "test"),
    "test_joint": ("test", "test"),
}


def read_json(path):
    def unique_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate JSON key: {key}")
            result[key] = value
        return result
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique_keys)


def canonical_name(value):
    value = unicodedata.normalize("NFKD", value.casefold())
    return "".join(c for c in value if c.isalnum() and not unicodedata.combining(c))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_taxonomy(taxonomy):
    require(taxonomy.get("state") in ("draft", "frozen"), "invalid taxonomy state")
    require(taxonomy.get("input_fields") == list(INPUT_FIELDS), "taxonomy must use seven allowed fields")
    groups = taxonomy.get("groups", [])
    group_ids = [g["id"] for g in groups]
    require(len(group_ids) == len(set(group_ids)) and bool(groups), "duplicate or empty groups")
    categories = taxonomy.get("categories", [])
    ids = [category["id"] for category in categories]
    require(bool(ids) and len(ids) == len(set(ids)), "duplicate or empty categories")
    for category in categories:
        require(bool(re.fullmatch(r"K\d{3}", category["id"])), "invalid category ID")
        require(category["group_id"] in group_ids, "unknown main group")
        require(category.get("synthetic_role") in {"candidate", "annotation_only", "outside_synthetic_scope"}, "missing category scope")
        for key in ("name", "definition", "boundary_rule"):
            require(isinstance(category.get(key), str) and bool(category[key].strip()), f"missing {key}")
        for key in ("required_evidence", "positive_examples", "insufficient_examples"):
            values = category.get(key)
            require(isinstance(values, list) and bool(values) and all(isinstance(v, str) and v.strip() for v in values), f"missing {key}")
    require(set(taxonomy.get("annotation_statuses", {})) == {"in_scope", "ambiguous", "out_of_scope"}, "annotation states are not output labels")
    require(taxonomy.get("real_data_used_for_design") is False, "real test cannot define taxonomy")
    policy = taxonomy.get("output_class_policy", {})
    require(policy.get("final_target_ids") is None, "final target classes are not frozen in development")
    require(policy.get("legacy_unknown_id") == "K039" and policy.get("legacy_unknown_is_model_target") is False, "unknown annotation cannot silently become a target")


def validate_splits(splits):
    require(splits.get("selection_split") == "validation_joint", "wrong selection split")
    require(splits.get("group_keys") == ["account_id", "event_id", "series_id"], "incomplete grouping contract")
    require(splits.get("audit_after_preprocessing") is True, "audit must run after preprocessing")
    require(set(splits.get("conditions", {})) == set(CONDITIONS), "missing test condition")
    for name, (merchants, templates) in CONDITIONS.items():
        condition = splits["conditions"][name]
        require(condition == {"merchant_pool": merchants, "template_pool": templates}, f"wrong novelty contract: {name}")
    registries = splits.get("registries", {})
    require(set(registries) == {"development", "train", "validation", "test"}, "missing registry pools")
    for entity in ("merchant_ids", "template_family_ids"):
        seen = set()
        for name, pool in registries.items():
            values = pool.get(entity)
            require(isinstance(values, list) and all(isinstance(v, str) and v for v in values), "invalid registry")
            require(len(values) == len(set(values)), "duplicate registry member")
            require(not seen.intersection(values), f"overlapping {entity}: {name}")
            seen.update(values)
    require(set(splits.get("minimum_examples_per_class", {})) == set(CONDITIONS), "missing support requirements")
    for value in splits["minimum_examples_per_class"].values():
        require(value is None or (type(value) is int and value > 0), "invalid minimum support")
    requirements = splits.get("feasibility_requirements", {})
    for key in ("merchant_pool_minima", "template_pool_minima"):
        values = requirements.get(key, {})
        require(set(values) == {"train", "validation", "test"}, "incomplete structural minima")
        require(all(type(v) is int and v > 0 for v in values.values()), "invalid structural minimum")


def validate_catalog(catalog, snapshot, taxonomy):
    known_categories = {category["id"] for category in taxonomy["categories"]}
    records = {record["ico"]: record for record in snapshot["records"]}
    seen_ids, seen_aliases = set(), set()
    require(bool(catalog.get("merchants")), "empty merchant catalog")
    for merchant in catalog["merchants"]:
        require(merchant["id"] not in seen_ids, "duplicate merchant ID")
        seen_ids.add(merchant["id"])
        reference = records.get(merchant["ico"])
        require(reference is not None, "merchant has no registry evidence")
        require(merchant["legal_name"] == reference["legal_name"], "registry name mismatch")
        require(reference["registry_status"] == "AKTIVNI", "inactive registry record")
        require(reference["source_url"].startswith("https://ares.gov.cz/"), "not an ARES source")
        date.fromisoformat(reference["checked_on"])
        require(merchant.get("is_fictional") is False, "fictional merchant forbidden")
        require(merchant.get("bank_descriptor_verified") is False, "modeled names are not verified bank descriptors")
        require(bool(merchant.get("official_identity_url", "").startswith("https://")), "missing official identity source")
        aliases = merchant.get("aliases", [])
        require(bool(aliases) and all(isinstance(a, str) and a.strip() for a in aliases), "empty alias")
        canonical = {canonical_name(a) for a in aliases + [merchant["legal_name"]]}
        require(not seen_aliases.intersection(canonical), "alias shared across merchants")
        seen_aliases.update(canonical)
        require(bool(merchant.get("category_evidence")), "missing category evidence")
        for evidence in merchant["category_evidence"]:
            require(evidence["category_id"] in known_categories, "unknown catalog category")
            require(evidence.get("source_url", "").startswith("https://"), "missing service source")
            require(bool(evidence.get("summary")), "missing service evidence")


def load_protocol(config_dir):
    config_dir = Path(config_dir)
    protocol = {name.removesuffix(".json"): read_json(config_dir/name) for name in CONFIG_FILES}
    protocol["catalog"] = read_json(config_dir.parent/"data/source/merchant_catalog.json")
    protocol["registry"] = read_json(config_dir.parent/"data/source/registry_snapshot.json")
    protocol["legacy"] = load_legacy_sources(config_dir.parent/"data/source")
    validate_taxonomy(protocol["taxonomy"])
    validate_source_fidelity(protocol["taxonomy"], protocol["taxonomy_decisions"], protocol["legacy"])
    validate_splits(protocol["splits"])
    validate_catalog(protocol["catalog"], protocol["registry"], protocol["taxonomy"])
    preprocessing = protocol["preprocessing"]
    require(preprocessing.get("mode") == "remove", "unsupported preprocessing mode")
    require(preprocessing.get("rules") == list(PATTERNS), "preprocessing rules differ from implemented rules")
    require(preprocessing.get("same_for_all_splits") is True, "inconsistent preprocessing")
    generator = protocol["generator"]
    require(generator.get("phase") == "development", "final generation is not implemented in stage 0.1")
    require(protocol["taxonomy"]["state"] == "draft", "development generator requires a draft taxonomy")
    require(type(generator.get("rows")) is int and 1 <= generator["rows"] <= 10000, "invalid development row count")
    require(type(generator.get("accounts")) is int and 1 <= generator["accounts"] <= generator["rows"], "invalid account count")
    require(set(generator.get("seeds", {})) == {"events", "rendering", "split"}, "three independent seeds required")
    require(all(type(v) is int and v >= 0 for v in generator["seeds"].values()), "invalid seed")
    require(date.fromisoformat(generator["start_date"]) <= date.fromisoformat(generator["end_date"]), "invalid date interval")
    require(type(generator.get("missing_amount_rate")) in (int, float) and 0 <= generator["missing_amount_rate"] <= 1, "invalid missing amount rate")
    active = generator.get("categories", [])
    ids = [category["id"] for category in active]
    known = {category["id"] for category in protocol["taxonomy"]["categories"] if category["synthetic_role"] == "candidate"}
    require(bool(ids) and len(ids) == len(set(ids)) and set(ids) <= known, "invalid active categories")
    for category in active:
        require(type(category["minimum_cents"]) is int and type(category["maximum_cents"]) is int and 0 < category["minimum_cents"] <= category["maximum_cents"], "invalid spending interval")
        require(bool(category.get("items")) and all(isinstance(v, str) and v for v in category["items"]), "missing observable purchase content")
        require(any(category["id"] in {e["category_id"] for e in m["category_evidence"]} for m in protocol["catalog"]["merchants"]), "no verified provider for active category")
    registry = protocol["splits"]["registries"]["development"]
    require(set(registry["merchant_ids"]) == {m["id"] for m in protocol["catalog"]["merchants"]}, "catalog must use development identities only")
    require(set(registry["template_family_ids"]) == set(generator["templates"]), "development template registry mismatch")
    allowed_slots = {"item", "reference"}
    from string import Formatter
    for family, template in generator["templates"].items():
        require(set(template) == {"description", "message"}, f"wrong template fields: {family}")
        combined = " ".join(template.values())
        slots = {slot for _, slot, _, _ in Formatter().parse(combined) if slot is not None}
        require("item" in slots and slots <= allowed_slots, "templates must preserve purchase meaning without labels")
    protocol["source_hashes"] = {name: hashlib.sha256((config_dir/name).read_bytes()).hexdigest() for name in CONFIG_FILES}
    for name in ("merchant_catalog.json", "registry_snapshot.json"):
        protocol["source_hashes"][name] = hashlib.sha256((config_dir.parent/"data/source"/name).read_bytes()).hexdigest()
    for name in (*SOURCE_FILES, "manifest.json"):
        protocol["source_hashes"]["xllma/"+name] = hashlib.sha256((config_dir.parent/"data/source/xllma"/name).read_bytes()).hexdigest()
    return protocol


def protocol_summary(protocol):
    active = [category["id"] for category in protocol["generator"]["categories"]]
    return {
        "phase": "development",
        "taxonomy_state": protocol["taxonomy"]["state"],
        "category_count": len(protocol["taxonomy"]["categories"]),
        "main_group_count": len(protocol["taxonomy"]["groups"]),
        "candidate_category_count": sum(c["synthetic_role"] == "candidate" for c in protocol["taxonomy"]["categories"]),
        "final_target_category_ids": protocol["taxonomy"]["output_class_policy"]["final_target_ids"],
        "active_development_categories": active,
        "verified_merchant_count": len(protocol["catalog"]["merchants"]),
        "selection_split": protocol["splits"]["selection_split"],
        "final_ready": False,
        "pending": ["rozšířit a vyvážit katalog", "rezervovat finální identity a rodiny", "uzavřít podpory tříd na vývojovém pilotu", "implementovat a auditovat finální dělení", "uzamknout taxonomii a protokol"],
    }
