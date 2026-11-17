"""Scientific/data invariants of the first development generator."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from deep_bank.contracts import INPUT_FIELDS, ModelInputs
from deep_bank.generator import create_events, generate, render_events
from deep_bank.preprocessing import clean_inputs
from deep_bank.protocol import load_protocol, read_json, validate_catalog, validate_splits, validate_taxonomy

PROJECT = Path(__file__).resolve().parents[1]
CONFIGS = PROJECT/"configs"


def sample_inputs(**changes):
    return ModelInputs.from_dict({
        "booked_date": "2026-11-01", "counterparty_name": "Alza.cz",
        "amount": "-1250.00", "currency": "CZK",
        "transaction_type": "Odchozí platba kartou",
        "description": "Počítačový monitor", "message": "",
        **changes,
    })


class InputContractTests(unittest.TestCase):
    def test_zero_is_not_missing(self):
        self.assertEqual(sample_inputs(amount="0").amount, "0.00")
        self.assertIsNone(sample_inputs(amount=None).amount)

    def test_hidden_metadata_cannot_enter_input_contract(self):
        for name in ("category_id", "event_id", "account_id", "template_family_id", "row_id"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                ModelInputs.from_dict({**sample_inputs().to_dict(), name: "secret"})

    def test_exactly_seven_fields_required(self):
        values = sample_inputs().to_dict()
        del values["message"]
        with self.assertRaises(ValueError):
            ModelInputs.from_dict(values)

    def test_nonfinite_float_and_subcent_amounts_are_rejected(self):
        for amount in ("NaN", "Infinity", "1.001", 1.25, "invalid"):
            with self.subTest(amount=amount), self.assertRaises(ValueError):
                sample_inputs(amount=amount)

    def test_bad_date_and_currency_are_rejected(self):
        for values in ({"booked_date": "2026-02-30"}, {"booked_date": "1.11.2026"}, {"currency": "czk"}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                sample_inputs(**values)


class PreprocessingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load_protocol(CONFIGS)["preprocessing"]

    def test_identifiers_in_both_text_fields_are_removed(self):
        inputs = sample_inputs(
            description="Monitor; VS 123456789; účet 123456789/0100",
            message="Číslo faktury INV20260001; 4890 00** **** 1234; kontakt test@example.invalid",
        )
        cleaned = clean_inputs(inputs, self.config)
        for identifier in ("123456789", "0100", "INV20260001", "1234", "example.invalid"):
            self.assertNotIn(identifier, cleaned.description+cleaned.message)
        self.assertIn("Monitor", cleaned.description)

    def test_private_names_are_removed_without_adding_sequential_tokens(self):
        inputs = sample_inputs(counterparty_name="Jan Novák", message="Jan Novák, záloha na elektřinu")
        cleaned = clean_inputs(inputs, self.config, private_names=("Jan Novák",))
        self.assertEqual(cleaned.counterparty_name, "")
        self.assertIn("záloha na elektřinu", cleaned.message)
        self.assertNotIn("[", cleaned.message)

    def test_meaning_amount_date_currency_and_merchant_survive(self):
        inputs = sample_inputs(description="Monitor 27 palců, dodání 11/2026", message="účet 12/0100")
        cleaned = clean_inputs(inputs, self.config)
        for name in ("booked_date", "amount", "currency", "counterparty_name"):
            self.assertEqual(getattr(inputs, name), getattr(cleaned, name))
        self.assertIn("27 palců", cleaned.description)
        self.assertIn("11/2026", cleaned.description)
        self.assertNotIn("12/0100", cleaned.message)

    def test_zero_and_missing_survive_redaction(self):
        for amount in (None, "0.00"):
            inputs = sample_inputs(amount=amount)
            self.assertEqual(clean_inputs(inputs, self.config).amount, amount)

    def test_czech_iban_and_phone_are_removed(self):
        cleaned = clean_inputs(sample_inputs(message="CZ6508000000192000145399 +420 123 456 789"), self.config)
        self.assertEqual(cleaned.message, "")

    def test_cleaning_is_idempotent(self):
        first = clean_inputs(sample_inputs(message="Úhrada; VS 123456789;"), self.config)
        self.assertEqual(first, clean_inputs(first, self.config))

    def test_different_identifier_formats_have_same_model_meaning(self):
        training_like = sample_inputs(description="Monitor; VS 123456789")
        real_like = sample_inputs(description="Monitor; účet 987654321/0100")
        self.assertEqual(clean_inputs(training_like, self.config), clean_inputs(real_like, self.config))


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.protocol = load_protocol(CONFIGS)

    def test_taxonomy_has_defined_boundaries_and_separate_statuses(self):
        taxonomy = self.protocol["taxonomy"]
        validate_taxonomy(taxonomy)
        self.assertEqual(len(taxonomy["categories"]), 89)
        self.assertEqual(len(taxonomy["groups"]), 15)
        self.assertTrue(set(taxonomy["annotation_statuses"]).isdisjoint(c["id"] for c in taxonomy["categories"]))

    def test_unknown_group_and_duplicate_category_are_rejected(self):
        for mutate in (lambda t: t["categories"][0].update(group_id="missing"), lambda t: t["categories"].append(t["categories"][0])):
            taxonomy = deepcopy(self.protocol["taxonomy"])
            mutate(taxonomy)
            with self.assertRaises(ValueError):
                validate_taxonomy(taxonomy)

    def test_overlapping_reserved_merchants_or_template_families_are_rejected(self):
        for field in ("merchant_ids", "template_family_ids"):
            splits = deepcopy(self.protocol["splits"])
            for pool in ("train", "test"):
                splits["registries"][pool][field] = ["same-entity"]
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "overlapping"):
                validate_splits(splits)

    def test_wrong_joint_novelty_is_rejected(self):
        splits = deepcopy(self.protocol["splits"])
        splits["conditions"]["test_joint"]["template_pool"] = "train"
        with self.assertRaises(ValueError):
            validate_splits(splits)

    def test_registry_evidence_rejects_fictional_or_misnamed_provider(self):
        for change in ({"is_fictional": True}, {"legal_name": "Invented provider s.r.o."}):
            catalog = deepcopy(self.protocol["catalog"])
            catalog["merchants"][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_catalog(catalog, self.protocol["registry"], self.protocol["taxonomy"])

    def test_alias_shared_by_different_providers_is_rejected(self):
        catalog = deepcopy(self.protocol["catalog"])
        catalog["merchants"][1]["aliases"].append("ALZA.CZ")
        with self.assertRaisesRegex(ValueError, "alias shared"):
            validate_catalog(catalog, self.protocol["registry"], self.protocol["taxonomy"])

    def test_json_duplicate_keys_are_not_silently_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"bad.json"
            path.write_text('{"seed":1,"seed":2}')
            with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
                read_json(path)


class GenerationTests(unittest.TestCase):
    def setUp(self):
        self.protocol = load_protocol(CONFIGS)

    def test_event_generation_is_reproducible_and_rendering_seed_is_independent(self):
        original = create_events(self.protocol)
        self.assertEqual(original, create_events(self.protocol))
        changed = deepcopy(self.protocol)
        changed["generator"]["seeds"]["rendering"] += 1
        self.assertEqual(original, create_events(changed))
        self.assertNotEqual(render_events(original, self.protocol)[0], render_events(original, changed)[0])

    def test_event_seed_changes_events(self):
        changed = deepcopy(self.protocol)
        changed["generator"]["seeds"]["events"] += 1
        self.assertNotEqual(create_events(self.protocol), create_events(changed))

    def test_input_and_metadata_have_exactly_matching_unique_join_keys(self):
        inputs, metadata = render_events(create_events(self.protocol), self.protocol)
        ids = [row["row_id"] for row in inputs]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids, [row["row_id"] for row in metadata])
        for row in inputs:
            self.assertEqual(set(row), {"row_id", "inputs"})
            self.assertEqual(set(row["inputs"]), set(INPUT_FIELDS))
            ModelInputs.from_dict(row["inputs"])

    def test_same_provider_can_have_different_observable_categories(self):
        inputs, metadata = render_events(create_events(self.protocol), self.protocol)
        pairs = [(record["inputs"], meta) for record, meta in zip(inputs, metadata) if meta["merchant_id"] == "merchant-alza"]
        self.assertEqual({meta["category_id"] for _, meta in pairs}, {"K020", "K009"})
        for record, meta in pairs:
            self.assertIn(meta["item"], record["description"]+record["message"])

    def test_label_and_group_identifiers_are_absent_from_model_input_text(self):
        inputs, metadata = render_events(create_events(self.protocol), self.protocol)
        for row, meta in zip(inputs, metadata):
            text = json.dumps(row["inputs"], ensure_ascii=False)
            for field in ("row_id", "event_id", "account_id", "merchant_id", "category_id", "main_group_id", "template_family_id"):
                self.assertNotIn(meta[field], text)

    def test_outputs_and_manifest_are_identical_in_two_directories(self):
        with tempfile.TemporaryDirectory() as directory:
            left, right = Path(directory)/"left", Path(directory)/"right"
            generate(CONFIGS, left)
            generate(CONFIGS, right)
            self.assertEqual({p.name:p.read_bytes() for p in left.iterdir()}, {p.name:p.read_bytes() for p in right.iterdir()})
            manifest = read_json(left/"manifest.json")
            self.assertFalse(manifest["final_ready"])
            self.assertFalse(manifest["real_data_used"])
            for name, expected in manifest["output_hashes"].items():
                self.assertEqual(hashlib.sha256((left/name).read_bytes()).hexdigest(), expected)

    def test_existing_output_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)/"existing"
            output.mkdir()
            sentinel = output/"keep.txt"
            sentinel.write_text("private data must survive")
            with self.assertRaises(FileExistsError):
                generate(CONFIGS, output)
            self.assertEqual(list(output.iterdir()), [sentinel])
            self.assertEqual(sentinel.read_text(), "private data must survive")

    def test_fresh_processes_and_python_hash_seeds_produce_identical_files(self):
        with tempfile.TemporaryDirectory() as directory:
            roots = [Path(directory)/"one", Path(directory)/"two"]
            for seed, output in zip(("11", "987"), roots):
                environment = {**os.environ, "PYTHONHASHSEED":seed, "PYTHONDONTWRITEBYTECODE":"1", "PYTHONPATH":str(PROJECT/"src")}
                subprocess.run([sys.executable,"-m","deep_bank","generate","--configs",str(CONFIGS),"--output-dir",str(output)], env=environment, capture_output=True, check=True)
            for filename in ("transactions.jsonl", "metadata.jsonl", "manifest.json"):
                self.assertEqual((roots[0]/filename).read_bytes(), (roots[1]/filename).read_bytes())

    def test_final_readiness_gate_fails_explicitly(self):
        result = subprocess.run([sys.executable,"-m","deep_bank","validate","--configs",str(CONFIGS),"--require-final"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertFalse(json.loads(result.stdout)["final_ready"])

    def test_unsupported_final_generation_and_missing_provider_are_rejected(self):
        for change in ({"phase":"final"}, {"categories":[{"id":"K067","minimum_cents":1,"maximum_cents":2,"items":["směna"]}]}):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                shutil.copytree(PROJECT/"configs", root/"configs")
                shutil.copytree(PROJECT/"data", root/"data")
                config = read_json(root/"configs/generator.json")
                config.update(change)
                (root/"configs/generator.json").write_text(json.dumps(config))
                with self.assertRaises(ValueError):
                    generate(root/"configs", root/"output")
                self.assertFalse((root/"output").exists())


if __name__ == "__main__":
    unittest.main()
