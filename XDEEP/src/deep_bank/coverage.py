"""Category feasibility audit; legacy counts never count as new training support."""
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

from .preprocessing import redact_text
from .protocol import canonical_name, load_protocol, read_json

FINAL_POOLS = ("train", "validation", "test")


def _identity_groups(merchants, preprocessing):
    """Conservative connected components by IČO and cleaned names/brands/aliases."""
    parents = {m["id"]: m["id"] for m in merchants}

    def root(value):
        while parents[value] != value:
            value = parents[value]
        return value

    seen = {}
    for merchant in merchants:
        keys = {("ico", merchant["ico"])}
        for value in [merchant["legal_name"], merchant.get("brand", ""), *merchant["aliases"]]:
            cleaned = redact_text(value, rule_names=preprocessing["rules"])
            name = canonical_name(cleaned)
            if name:
                keys.add(("name", name))
        for key in sorted(keys):
            if key in seen:
                left, right = root(merchant["id"]), root(seen[key])
                parents[max(left, right)] = min(left, right)
            seen[key] = merchant["id"]
    return {m["id"]: root(m["id"]) for m in merchants}


def development_support(directory, protocol):
    """Verify saved development outputs before using their row counts."""
    directory = Path(directory)
    manifest = read_json(directory/"manifest.json")
    if manifest.get("phase") != "development" or manifest.get("real_data_used") is not False:
        raise ValueError("only synthetic development outputs can define this support audit")
    if manifest.get("source_hashes") != protocol["source_hashes"]:
        raise ValueError("development outputs use a different taxonomy or protocol")
    if set(manifest.get("output_hashes", {})) != {"transactions.jsonl", "metadata.jsonl"}:
        raise ValueError("incomplete development output hashes")
    for name, expected in manifest["output_hashes"].items():
        if hashlib.sha256((directory/name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"development output hash mismatch: {name}")
    rows = [json.loads(line) for line in (directory/"metadata.jsonl").read_text(encoding="utf-8").splitlines()]
    if len(rows) != manifest["rows"] or len({r["row_id"] for r in rows}) != len(rows):
        raise ValueError("invalid development row counts or duplicate IDs")
    known = {c["id"] for c in protocol["taxonomy"]["categories"] if c["synthetic_role"] == "candidate"}
    if any(r.get("phase") != "development" or r.get("category_id") not in known for r in rows):
        raise ValueError("invalid development category or phase")
    return dict(Counter(r["category_id"] for r in rows))


def build_taxonomy_audit(protocol, development_counts=None):
    categories = protocol["taxonomy"]["categories"]
    ids = {c["id"] for c in categories}
    if development_counts is not None and (
        not set(development_counts) <= ids or
        any(type(n) is not int or n < 0 for n in development_counts.values())
    ):
        raise ValueError("invalid new development support")
    legacy = {r["Kod kategorie"]: r for r in protocol["legacy"]["categories"]}
    inventory = protocol["legacy"]["catalog_inventory"]["entries"]
    merchants = protocol["catalog"]["merchants"]
    registries = protocol["splits"]["registries"]
    requirements = protocol["splits"]["feasibility_requirements"]
    identities = _identity_groups(merchants, protocol["preprocessing"])
    membership = {}
    for pool, registry in registries.items():
        for merchant_id in registry["merchant_ids"]:
            if merchant_id not in identities:
                raise ValueError("reserved merchant missing from verified catalog")
            membership.setdefault(identities[merchant_id], set()).add(pool)
    collisions = sorted(identity for identity, pools in membership.items() if len(pools) > 1)
    active = {c["id"] for c in protocol["generator"]["categories"]}
    templates = protocol["generator"]["templates"]
    signatures = {}
    for family, template in templates.items():
        fields = [redact_text(template[field].format(item="význam služby", reference="73124685"), rule_names=protocol["preprocessing"]["rules"]) for field in ("description", "message")]
        # Exact cleaned collisions are detectable; semantic family novelty still needs review.
        signature = tuple(canonical_name(field) for field in fields)
        signatures.setdefault(signature, []).append(family)
    colliding_families = sorted(f for values in signatures.values() if len(values) > 1 for f in values)
    missing_families = sorted({f for r in registries.values() for f in r["template_family_ids"]} - set(templates))
    result = []
    for category in categories:
        code = category["id"]
        supporting_ids = {m["id"] for m in merchants if code in {e["category_id"] for e in m["category_evidence"]}}
        supporting_entities = {identities[mid] for mid in supporting_ids}
        pools = {
            pool: sorted(entity for entity in supporting_entities if membership.get(entity) == {pool})
            for pool in ("development", *FINAL_POOLS)
        }
        merchant_deficits = {pool: max(0, requirements["merchant_pool_minima"][pool]-len(pools[pool])) for pool in FINAL_POOLS}
        families = {
            pool: sorted(f for f in registries[pool]["template_family_ids"] if f in templates and f not in colliding_families)
            if code in active else [] for pool in FINAL_POOLS
        }
        family_deficits = {pool: max(0, requirements["template_pool_minima"][pool]-len(families[pool])) for pool in FINAL_POOLS}
        entries = [e for e in inventory if e["category_id"] == code]
        candidates = {canonical_name(e["public_name"]) for e in entries if e["review_candidate"]}
        blocks = []
        if category["synthetic_role"] != "candidate":
            blocks.append(category["synthetic_role"])
        if not supporting_entities:
            blocks.append("no_new_verified_category_evidence")
        if any(merchant_deficits.values()):
            blocks.append("missing_reserved_independent_merchants")
        if any(family_deficits.values()):
            blocks.append("missing_reserved_template_families")
        if any(v is None for v in protocol["splits"]["minimum_examples_per_class"].values()):
            blocks.append("example_minima_not_frozen")
        if development_counts is None or development_counts.get(code, 0) == 0:
            blocks.append("no_audited_new_development_rows")
        if code in {"K018", "K063"}:
            blocks.append("institutional_scope_and_identity_review")
        result.append({
            "category_id": code, "category": category["name"], "group_id": category["group_id"],
            "synthetic_role": category["synthetic_role"],
            "legacy_reference_heuristic_rows": int(legacy[code]["Cetnost originalni radky"]),
            "legacy_generator_rows": int(legacy[code]["Cetnost synteticke radky"]),
            "legacy_zero_combined_support": int(legacy[code]["Cetnost spolecne radky"]) == 0,
            "legacy_catalog_entries": len(entries),
            "legacy_candidate_names_upper_bound": len(candidates),
            "legacy_entries_requiring_other_review": sum(not e["review_candidate"] for e in entries),
            "new_verified_independent_entities": len(supporting_entities),
            "new_development_rows": None if development_counts is None else development_counts.get(code, 0),
            "merchant_identities_by_pool": pools,
            "merchant_deficits_by_pool": merchant_deficits,
            "template_families_by_pool": families,
            "template_deficits_by_pool": family_deficits,
            "structural_minima_met": category["synthetic_role"] == "candidate" and not any(merchant_deficits.values()) and not any(family_deficits.values()),
            "blockers": blocks,
        })
    candidates = [r for r in result if r["synthetic_role"] == "candidate"]
    return {
        "schema_version": 1, "phase": "development_feasibility", "final_ready": False,
        "private_transaction_data_used": False,
        "source_hashes": protocol["source_hashes"],
        "summary": {
            "legacy_categories": len(result), "main_groups": len(protocol["taxonomy"]["groups"]),
            "candidate_categories": len(candidates),
            "annotation_only": [r["category_id"] for r in result if r["synthetic_role"] == "annotation_only"],
            "outside_synthetic_scope": [r["category_id"] for r in result if r["synthetic_role"] == "outside_synthetic_scope"],
            "legacy_zero_support_categories": [r["category_id"] for r in result if r["legacy_zero_combined_support"]],
            "legacy_catalog_entries": len(inventory),
            "legacy_review_candidate_entries": sum(e["review_candidate"] for e in inventory),
            "legacy_categories_with_at_least_three_candidate_names": sum(r["legacy_candidate_names_upper_bound"] >= 3 for r in result),
            "new_verified_entities": len(set(identities.values())),
            "categories_with_new_verified_evidence": sum(r["new_verified_independent_entities"] > 0 for r in result),
            "audited_development_rows": None if development_counts is None else sum(development_counts.values()),
            "candidates_meeting_structural_minima": sum(r["structural_minima_met"] for r in candidates),
        },
        "identity_collisions_across_pools": collisions,
        "template_collisions_after_preprocessing": colliding_families,
        "reserved_families_without_implementation": missing_families,
        "limitations": [
            "Staré četnosti jsou syntetické scénáře a heuristika, nikoli nové train/test příklady nebo ruční pravda.",
            "Historické kandidátní názvy jsou pouze horní mez před kontrolou identity, současné nabídky a velikosti; nepřevádějí se do ověřeného katalogu.",
            "Minimálně jedna nezávislá identita a jedna rodina v každém ze tří poolů jsou nutné strukturální podmínky, nikoli dostatečný benchmark.",
            "Detekce shodných očištěných šablon neprokazuje významovou nezávislost různých rodin; tu doplní revize etapy 0.3/0.4.",
            "Audit nepoužívá reálný test; cílové třídy, kvóty příkladů, finální řezy a pilot zůstávají neuzavřené.",
        ],
        "categories": result,
    }


def write_taxonomy_audit(config_dir, output_dir, development_dir=None):
    protocol = load_protocol(config_dir)
    counts = None if development_dir is None else development_support(development_dir, protocol)
    report = build_taxonomy_audit(protocol, counts)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=False)
    (output/"audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    with (output/"categories.csv").open("w", encoding="utf-8", newline="") as handle:
        fields = ["category_id", "category", "group_id", "synthetic_role", "legacy_reference_heuristic_rows", "legacy_generator_rows", "legacy_zero_combined_support", "legacy_catalog_entries", "legacy_candidate_names_upper_bound", "new_verified_independent_entities", "new_development_rows", "missing_merchant_pools", "missing_template_pools", "blockers"]
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter=";")
        writer.writeheader()
        for row in report["categories"]:
            writer.writerow({**{k: row[k] for k in fields if k not in {"missing_merchant_pools", "missing_template_pools", "blockers"}}, "missing_merchant_pools": ",".join(p for p,n in row["merchant_deficits_by_pool"].items() if n), "missing_template_pools": ",".join(p for p,n in row["template_deficits_by_pool"].items() if n), "blockers": ",".join(row["blockers"])})
    title = "Audit návaznosti kategorií XLLMA → XDEEP"
    lines = [title, "="*len(title), "", "Vývojový audit; finální data ani cílové třídy nejsou uzamčené.", "", *[f"* {key}: {value}" for key,value in report["summary"].items()], "", *report["limitations"], "", "Podrobnosti všech 89 kategorií: categories.csv a audit.json.", ""]
    (output/"report.rst").write_text("\n".join(lines), encoding="utf-8")
    return {"output_dir": str(output), **report["summary"], "final_ready": False}
