"""Provenance, scope and counterexamples to misleading category coverage."""
from copy import deepcopy
import csv
import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest

from deep_bank.coverage import build_taxonomy_audit, development_support, write_taxonomy_audit
from deep_bank.generator import generate
from deep_bank.protocol import load_protocol, validate_taxonomy
from deep_bank.taxonomy import load_legacy_sources, validate_source_fidelity

PROJECT = Path(__file__).resolve().parents[1]
CONFIGS = PROJECT/"configs"


class TaxonomyProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.protocol = load_protocol(CONFIGS)

    def test_all_original_ids_names_and_hierarchy_survive(self):
        original = {r["Kod kategorie"]: (r["Kategorie"], r["Kod hlavni kategorie"]) for r in self.protocol["legacy"]["categories"]}
        actual = {r["id"]: (r["name"], r["group_id"]) for r in self.protocol["taxonomy"]["categories"]}
        self.assertEqual(actual, original)
        self.assertEqual(set(actual), {f"K{i:03d}" for i in range(1, 90)})
        groups = {g["id"]: g["name"] for g in self.protocol["taxonomy"]["groups"]}
        self.assertEqual(groups["G01"], "Příjmy")
        self.assertEqual(groups["G05"], "Doprava")

    def test_missing_renamed_or_regrouped_category_is_rejected(self):
        for change in ("delete", "name", "group_id"):
            taxonomy = deepcopy(self.protocol["taxonomy"])
            if change == "delete":
                taxonomy["categories"].pop()
            else:
                taxonomy["categories"][0][change] = "changed"
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "differs"):
                validate_source_fidelity(taxonomy, self.protocol["taxonomy_decisions"], self.protocol["legacy"])

    def test_unknown_and_private_transfer_are_retained_with_explicit_limits(self):
        taxonomy = self.protocol["taxonomy"]
        roles = {r["id"]: r["synthetic_role"] for r in taxonomy["categories"]}
        self.assertEqual(roles["K039"], "annotation_only")
        self.assertEqual(roles["K047"], "outside_synthetic_scope")
        self.assertEqual(sum(role == "candidate" for role in roles.values()), 87)
        self.assertIsNone(taxonomy["output_class_policy"]["final_target_ids"])
        changed = deepcopy(taxonomy)
        changed["output_class_policy"]["legacy_unknown_is_model_target"] = True
        with self.assertRaises(ValueError):
            validate_taxonomy(changed)

    def test_boundary_references_point_to_existing_legacy_categories(self):
        categories = self.protocol["taxonomy"]["categories"]
        known = {r["id"] for r in categories}
        for row in categories:
            with self.subTest(category=row["id"]):
                references = set(re.findall(r"\bK\d{3}\b", json.dumps(row, ensure_ascii=False)))
                self.assertLessEqual(references, known)
                self.assertNotEqual(row["positive_examples"], row["insufficient_examples"])

    def test_source_corruption_is_rejected_before_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree(PROJECT/"data/source/xllma", root/"xllma")
            with (root/"xllma/category_dictionary.csv").open("a") as handle:
                handle.write("corruption\n")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                load_legacy_sources(root)

    def test_project_copy_runs_without_original_xllma_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shutil.copytree(CONFIGS, root/"configs")
            shutil.copytree(PROJECT/"data", root/"data")
            result = generate(root/"configs", root/"output")
            self.assertEqual(result["category_support"], {"K009": 40, "K020": 40, "K052": 40})
            metadata = [json.loads(line) for line in (root/"output/metadata.jsonl").read_text().splitlines()]
            self.assertEqual({r["main_group_id"] for r in metadata}, {"G02", "G03", "G04"})

    def test_annotation_only_or_private_transfer_cannot_be_generated_as_purchase(self):
        for code in ("K039", "K047"):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                shutil.copytree(CONFIGS, root/"configs")
                shutil.copytree(PROJECT/"data", root/"data")
                path = root/"configs/generator.json"
                config = json.loads(path.read_text())
                config["categories"][0]["id"] = code
                path.write_text(json.dumps(config))
                with self.assertRaisesRegex(ValueError, "invalid active categories"):
                    load_protocol(root/"configs")


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self.protocol = load_protocol(CONFIGS)

    def test_legacy_nonzero_rows_do_not_hide_missing_new_support(self):
        report = build_taxonomy_audit(self.protocol)
        rows = {r["category_id"]: r for r in report["categories"]}
        self.assertGreater(rows["K074"]["legacy_generator_rows"], 0)
        self.assertIsNone(rows["K074"]["new_development_rows"])
        self.assertEqual(rows["K074"]["new_verified_independent_entities"], 0)
        self.assertFalse(rows["K074"]["structural_minima_met"])
        self.assertFalse(report["final_ready"])

    def test_development_merchants_and_three_old_names_are_not_reserved_pools(self):
        report = build_taxonomy_audit(self.protocol, {"K052": 40, "K020": 40, "K009": 40})
        grocery = next(r for r in report["categories"] if r["category_id"] == "K052")
        self.assertGreaterEqual(grocery["legacy_candidate_names_upper_bound"], 3)
        self.assertEqual(grocery["new_verified_independent_entities"], 1)
        self.assertEqual(grocery["new_development_rows"], 40)
        self.assertEqual(grocery["merchant_deficits_by_pool"], {"train": 1, "validation": 1, "test": 1})
        self.assertEqual(grocery["template_deficits_by_pool"], {"train": 1, "validation": 1, "test": 1})
        self.assertEqual(report["summary"]["candidates_meeting_structural_minima"], 0)

    def test_duplicate_ico_does_not_add_an_independent_provider(self):
        duplicate = deepcopy(self.protocol["catalog"]["merchants"][1])
        duplicate.update(id="same-company-second-id", legal_name="Another spelling", brand="Other brand", aliases=["Other alias"])
        self.protocol["catalog"]["merchants"].append(duplicate)
        registries = self.protocol["splits"]["registries"]
        registries["test"]["merchant_ids"].append(duplicate["id"])
        report = build_taxonomy_audit(self.protocol)
        grocery = next(r for r in report["categories"] if r["category_id"] == "K052")
        self.assertEqual(grocery["new_verified_independent_entities"], 1)
        self.assertEqual(grocery["merchant_identities_by_pool"]["test"], [])
        self.assertTrue(report["identity_collisions_across_pools"])

    def test_brand_alias_collision_survives_changed_ico_and_spelling(self):
        duplicate = deepcopy(self.protocol["catalog"]["merchants"][1])
        duplicate.update(id="alias-second-id", ico="fixture-second-ico", legal_name="Fixture", brand="RÓHLÍK CZ", aliases=["RÓHLÍK CZ"])
        self.protocol["catalog"]["merchants"].append(duplicate)
        self.protocol["splits"]["registries"]["validation"]["merchant_ids"].append(duplicate["id"])
        report = build_taxonomy_audit(self.protocol)
        self.assertEqual(report["summary"]["new_verified_entities"], 2)
        self.assertTrue(report["identity_collisions_across_pools"])

    def test_same_template_after_identifier_removal_is_not_a_new_family(self):
        self.protocol["generator"]["templates"]["test-copy"] = {"description": "Objednávka: {item}", "message": "reference platby {reference}"}
        self.protocol["splits"]["registries"]["test"]["template_family_ids"].append("test-copy")
        report = build_taxonomy_audit(self.protocol)
        self.assertIn("test-copy", report["template_collisions_after_preprocessing"])
        grocery = next(r for r in report["categories"] if r["category_id"] == "K052")
        self.assertEqual(grocery["template_families_by_pool"]["test"], [])

    def test_unimplemented_reserved_family_does_not_count(self):
        self.protocol["splits"]["registries"]["test"]["template_family_ids"] = ["only-a-name"]
        report = build_taxonomy_audit(self.protocol)
        self.assertEqual(report["reserved_families_without_implementation"], ["only-a-name"])
        self.assertEqual(report["summary"]["candidates_meeting_structural_minima"], 0)

    def test_structural_fixture_can_meet_minima_without_becoming_a_final_benchmark(self):
        # These are unit-test fixtures, never entries of the actual verified catalog.
        for index, pool in enumerate(("train", "validation", "test")):
            merchant = {"id": f"fixture-{pool}", "ico": f"fixture-ico-{index}", "legal_name": f"Fixture legal {index}", "brand": f"Fixture brand {index}", "aliases": [f"Fixture alias {index}"], "category_evidence": [{"category_id": "K052"}]}
            self.protocol["catalog"]["merchants"].append(merchant)
            self.protocol["splits"]["registries"][pool]["merchant_ids"] = [merchant["id"]]
            family = f"fixture-{pool}"
            self.protocol["generator"]["templates"][family] = {"description": f"Fixture {pool}: {{item}}", "message": ""}
            self.protocol["splits"]["registries"][pool]["template_family_ids"] = [family]
        report = build_taxonomy_audit(self.protocol, {"K052": 40})
        grocery = next(r for r in report["categories"] if r["category_id"] == "K052")
        self.assertTrue(grocery["structural_minima_met"])
        self.assertIn("example_minima_not_frozen", grocery["blockers"])
        self.assertFalse(report["final_ready"])

    def test_fictional_accounting_and_plausible_entries_are_not_approved_candidates(self):
        entries = self.protocol["legacy"]["catalog_inventory"]["entries"]
        rejected = [e for e in entries if e["origin"] == "fictional-person" or e["historical_verification_status"] == "accounting_label" or e["historical_category_fit"] != "confirmed"]
        self.assertGreater(len(rejected), 5)
        self.assertTrue(all(not e["review_candidate"] for e in rejected))
        self.assertTrue(all(e["public_name"] is None for e in entries if e["origin"] == "fictional-person"))

    def test_saved_outputs_are_hash_checked_and_match_current_protocol(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)/"development"
            generate(CONFIGS, output)
            counts = development_support(output, self.protocol)
            self.assertEqual(counts, {"K052": 40, "K020": 40, "K009": 40})
            stale = deepcopy(self.protocol)
            stale["source_hashes"]["taxonomy.json"] = "changed"
            with self.assertRaisesRegex(ValueError, "different taxonomy"):
                development_support(output, stale)
            with (output/"metadata.jsonl").open("a") as handle:
                handle.write('{}\n')
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                development_support(output, self.protocol)

    def test_saved_report_contains_all_categories_and_distinguishes_zero_from_unmeasured(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)/"audit"
            write_taxonomy_audit(CONFIGS, output)
            report = json.loads((output/"audit.json").read_text())
            with (output/"categories.csv").open(newline="") as handle:
                rows = list(csv.DictReader(handle, delimiter=";"))
            self.assertEqual(len(rows), 89)
            self.assertEqual(len(report["summary"]["legacy_zero_support_categories"]), 14)
            self.assertTrue(all(r["new_development_rows"] is None for r in report["categories"]))
            with self.assertRaises(FileExistsError):
                write_taxonomy_audit(CONFIGS, output)

    def test_invalid_support_cannot_be_hidden_in_audit(self):
        for counts in ({"C01": 100}, {"K052": -1}, {"K052": True}):
            with self.subTest(counts=counts), self.assertRaises(ValueError):
                build_taxonomy_audit(self.protocol, counts)


if __name__ == "__main__":
    unittest.main()
