"""Two-stage, offline development generation with separately seeded rendering."""
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import platform
import random

from . import __version__
from .contracts import ModelInputs
from .preprocessing import clean_inputs
from .protocol import load_protocol, protocol_summary


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def independent_rng(seed, namespace):
    digest = hashlib.sha256(f"{seed}:{namespace}".encode()).digest()
    return random.Random(int.from_bytes(digest, "big"))


@dataclass(frozen=True)
class Event:
    row_id: str
    event_id: str
    account_id: str
    merchant_id: str
    category_id: str
    booked_date: str
    amount: str | None
    item: str


def create_events(protocol):
    config = protocol["generator"]
    rng = independent_rng(config["seeds"]["events"], "events-v1")
    categories = config["categories"]
    # Deliberately balanced smoke data, not a population estimate or final pilot.
    assignment = [categories[i % len(categories)] for i in range(config["rows"])]
    rng.shuffle(assignment)
    start, end = date.fromisoformat(config["start_date"]), date.fromisoformat(config["end_date"])
    events = []
    for index, category in enumerate(assignment):
        providers = [m for m in protocol["catalog"]["merchants"] if category["id"] in {e["category_id"] for e in m["category_evidence"]}]
        merchant = rng.choice(providers)
        day = start + timedelta(days=rng.randrange((end-start).days + 1))
        cents = rng.randint(category["minimum_cents"], category["maximum_cents"])
        amount = format(-Decimal(cents)/100, ".2f")
        if rng.random() < config["missing_amount_rate"]:
            amount = None
        identity = f"D-{rng.getrandbits(128):032x}"
        events.append(Event(identity, f"E-{index:08d}", f"A-{rng.randrange(config['accounts']):04d}", merchant["id"], category["id"], day.isoformat(), amount, rng.choice(category["items"])))
    if len({event.row_id for event in events}) != len(events):
        raise ValueError("generated duplicate join keys")
    return events


def render_events(events, protocol):
    config = protocol["generator"]
    rng = independent_rng(config["seeds"]["rendering"], "rendering-v1")
    merchants = {m["id"]: m for m in protocol["catalog"]["merchants"]}
    groups = {c["id"]: c["group_id"] for c in protocol["taxonomy"]["categories"]}
    inputs, metadata = [], []
    for event in events:
        family = rng.choice(list(config["templates"]))
        template = config["templates"][family]
        values = {"item": event.item, "reference": str(rng.randrange(10000000, 100000000))}
        record = ModelInputs(event.booked_date, rng.choice(merchants[event.merchant_id]["aliases"]), event.amount, "CZK", "Odchozí platba kartou", template["description"].format(**values), template["message"].format(**values))
        record = clean_inputs(record, protocol["preprocessing"])
        inputs.append({"row_id": event.row_id, "inputs": record.to_dict()})
        metadata.append({**asdict(event), "main_group_id": groups[event.category_id], "template_family_id": family, "series_id": None, "annotation_status": "in_scope", "phase": "development"})
    return inputs, metadata


def generate(config_dir, output_dir):
    protocol = load_protocol(config_dir)
    summary = protocol_summary(protocol)
    events = create_events(protocol)
    inputs, metadata = render_events(events, protocol)
    output = Path(output_dir)
    payloads = {
        "transactions.jsonl": b"".join(encoded(row) for row in inputs),
        "metadata.jsonl": b"".join(encoded(row) for row in metadata),
    }
    package = Path(__file__).parent
    source_hashes = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(package.glob("*.py"))}
    manifest = {
        "format_version": 1,
        "generator_version": __version__,
        "python_version": platform.python_version(),
        "phase": "development",
        "final_ready": False,
        "real_data_used": False,
        "rows": len(inputs),
        "category_support": dict(sorted(Counter(e.category_id for e in events).items())),
        "seeds": protocol["generator"]["seeds"],
        "split_seed_reserved_not_used": True,
        "config_snapshots": {key: protocol[key] for key in ("taxonomy", "taxonomy_decisions", "splits", "preprocessing", "generator", "catalog", "registry")},
        "source_hashes": protocol["source_hashes"],
        "code_hashes": source_hashes,
        "output_hashes": {name: hashlib.sha256(data).hexdigest() for name, data in payloads.items()},
        "limitations": summary["pending"] + ["jen tři aktivní kategorie a dvě firmy", "pouze kartové nákupy s viditelným obsahem", "žádné finální řezy ani ML metriky", "technická redakce není plná anonymizace"],
    }
    payloads["manifest.json"] = encoded(manifest)
    # Never overwrite existing data, even if they came from an earlier run.
    output.mkdir(parents=True, exist_ok=False)
    for name, payload in payloads.items():
        with (output/name).open("xb") as handle:
            handle.write(payload)
    return {"output_dir": str(output), "rows": len(inputs), "category_support": manifest["category_support"], "phase": "development", "final_ready": False}
