"""Textové vstupy, kontrola schémat, klíčů a vazeb Olistu."""

import csv
from contextlib import closing
from dataclasses import dataclass
import os
from pathlib import Path
import sqlite3
from tempfile import mkstemp

import pandas as pd

from .io import sha256_file, write_json
from .source import SOURCE_FILES, TRANSLATION_FILE, verify_sources
from .state import invalidate_active_run, project_lock


SCHEMAS = {
    "orders": (
        "order_id", "customer_id", "order_status", "order_purchase_timestamp",
        "order_approved_at", "order_delivered_carrier_date",
        "order_delivered_customer_date", "order_estimated_delivery_date",
    ),
    "customers": (
        "customer_id", "customer_unique_id", "customer_zip_code_prefix",
        "customer_city", "customer_state",
    ),
    "order_items": (
        "order_id", "order_item_id", "product_id", "seller_id",
        "shipping_limit_date", "price", "freight_value",
    ),
    "products": (
        "product_id", "product_category_name", "product_name_lenght",
        "product_description_lenght", "product_photos_qty", "product_weight_g",
        "product_length_cm", "product_height_cm", "product_width_cm",
    ),
    "sellers": ("seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"),
    "order_payments": (
        "order_id", "payment_sequential", "payment_type",
        "payment_installments", "payment_value",
    ),
    "order_reviews": (
        "review_id", "order_id", "review_score", "review_comment_title",
        "review_comment_message", "review_creation_date", "review_answer_timestamp",
    ),
}
PRIMARY_KEYS = {
    "orders": ("order_id",),
    "customers": ("customer_id",),
    "order_items": ("order_id", "order_item_id"),
    "products": ("product_id",),
    "sellers": ("seller_id",),
    "order_payments": ("order_id", "payment_sequential"),
}
RELATIONS = (
    ("orders", "customer_id", "customers"),
    ("order_items", "order_id", "orders"),
    ("order_items", "product_id", "products"),
    ("order_items", "seller_id", "sellers"),
    ("order_payments", "order_id", "orders"),
    ("order_reviews", "order_id", "orders"),
)
TIME_COLUMNS = {
    "orders": SCHEMAS["orders"][3:],
    "order_items": ("shipping_limit_date",),
    "order_reviews": ("review_creation_date", "review_answer_timestamp"),
}
BRAZIL_STATES = frozenset(
    "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()
)
TRANSLATION_COLUMNS = ("product_category_name", "product_category_name_english")


@dataclass
class ImportedData:
    raw_tables: dict[str, pd.DataFrame]
    tables: dict[str, pd.DataFrame]
    audit: dict
    translation: pd.DataFrame | None = None


def read_text_csv(path: Path, columns: tuple[str, ...]) -> pd.DataFrame:
    # CSV parser zachová i doslovné hodnoty NA/NULL a odhalí nestejně dlouhé řádky.
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        rows = []
        try:
            header = next(reader, [])
            if header != list(columns):
                raise ValueError(f"Nesprávné schéma {path.name}: {header}, očekáváno {list(columns)}")
            for row in reader:
                if len(row) != len(columns):
                    raise ValueError(f"Nesprávný počet polí v {path.name}, řádek {reader.line_num}.")
                rows.append(row)
        except csv.Error as error:
            raise ValueError(f"Neplatné CSV {path.name}, řádek {reader.line_num}: {error}") from error
    return pd.DataFrame(rows, columns=columns, dtype="string").replace("", pd.NA)


def _require_key(table: pd.DataFrame, name: str, keys: tuple[str, ...]) -> None:
    for key in keys:
        missing = table[key].isna() | table[key].astype("string").str.strip().eq("").fillna(False)
        if missing.any():
            raise ValueError(f"Chybí povinný klíč {name}.{key}: {int(missing.sum())} řádků.")
    duplicates = table.duplicated(subset=list(keys), keep=False)
    if duplicates.any():
        example = table.loc[duplicates, list(keys)].head(3).to_dict(orient="records")
        raise ValueError(f"Konfliktní klíč {name} {keys}: {example}")


def _positive_integer_key(values: pd.Series, label: str) -> pd.Series:
    valid = values.str.fullmatch(r"[0-9]+", na=False)
    if not valid.all():
        raise ValueError(f"Klíč {label} musí obsahovat kladná celá čísla.")
    numbers = values.map(int)
    if not numbers.between(1, 2**63 - 1).all():
        raise ValueError(f"Klíč {label} musí být kladné celé číslo v rozsahu int64.")
    return numbers.astype("Int64")


def validate_tables(raw_tables: dict[str, pd.DataFrame]) -> ImportedData:
    if set(raw_tables) != set(SCHEMAS):
        raise ValueError("Import vyžaduje právě sedm hlavních tabulek Olistu.")
    originals = {}
    tables = {}
    audit = {"scope": "raw_import", "sources": {}, "relations": []}
    for name, columns in SCHEMAS.items():
        raw = raw_tables[name].copy().reset_index(drop=True)
        if list(raw.columns) != list(columns):
            raise ValueError(f"Nesprávné schéma tabulky {name}: {list(raw.columns)}")
        raw = raw.astype("string").replace("", pd.NA)
        originals[name] = raw
        table = raw.drop_duplicates().copy()
        stats = {
            "columns": list(columns),
            "rows": len(raw),
            "clean_rows": len(table),
            "exact_duplicates": len(raw) - len(table),
            "missing": {column: int(raw[column].isna().sum()) for column in columns},
            "invalid_values": {},
        }
        if name == "order_items":
            table["order_item_id"] = _positive_integer_key(table["order_item_id"], "order_items.order_item_id")
        elif name == "order_payments":
            table["payment_sequential"] = _positive_integer_key(
                table["payment_sequential"], "order_payments.payment_sequential"
            )
        if name in PRIMARY_KEYS:
            _require_key(table, name, PRIMARY_KEYS[name])
            stats["primary_key"] = list(PRIMARY_KEYS[name])
        else:
            # Číslo původního řádku je stabilní i po odstranění přesných kopií.
            table.insert(0, "review_row_id", table.index + 1)
            stats["primary_key"] = ["review_row_id"]
            stats["duplicate_review_ids"] = int(table["review_id"].dropna().duplicated().sum())

        for column in TIME_COLUMNS.get(name, ()):
            values = table[column]
            shape = values.str.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}", na=False)
            parsed = pd.to_datetime(values.where(shape), format="%Y-%m-%d %H:%M:%S", errors="coerce", exact=True)
            stats["invalid_values"][column] = int((values.notna() & parsed.isna()).sum())
            table[column] = parsed
        if name in ("customers", "sellers"):
            prefix = "customer" if name == "customers" else "seller"
            state = f"{prefix}_state"
            values = table[state].str.strip().str.upper()
            invalid = values.notna() & ~values.isin(BRAZIL_STATES)
            stats["invalid_values"][state] = int(invalid.sum())
            table[state] = values.mask(invalid)
            zipcode = f"{prefix}_zip_code_prefix"
            values = table[zipcode]
            valid = values.str.fullmatch(r"[0-9]{1,5}", na=False)
            stats["invalid_values"][zipcode] = int((values.notna() & ~valid).sum())
            table[zipcode] = values.where(valid).str.zfill(5)
        audit["sources"][name] = stats
        tables[name] = table.reset_index(drop=True)

    for child, key, parent in RELATIONS:
        foreign = tables[child][key]
        parent_keys = tables[parent][key]
        unmatched = foreign.isna() | ~foreign.isin(parent_keys)
        if unmatched.any():
            raise ValueError(f"Neplatný cizí klíč {child}.{key} → {parent}.{key}: {int(unmatched.sum())} řádků.")
        counts = foreign.value_counts()
        audit["relations"].append({
            "child": child, "fk": key, "parent": parent, "unmatched": 0,
            "max_children": int(counts.max()) if len(counts) else 0,
            "parents_without_children": int((~parent_keys.isin(foreign)).sum()),
        })
    return ImportedData(originals, tables, audit)


def load_dataset(root: Path) -> ImportedData:
    raw_dir = root / "data" / "raw"
    manifest = verify_sources(raw_dir)
    data = validate_tables({
        name: read_text_csv(raw_dir / SOURCE_FILES[name], columns)
        for name, columns in SCHEMAS.items()
    })
    for name, filename in SOURCE_FILES.items():
        path = raw_dir / filename
        data.audit["sources"][name].update({"bytes": path.stat().st_size, "sha256": sha256_file(path)})
    data.audit["source_metadata"] = manifest
    if TRANSLATION_FILE in manifest["files"]:
        translation = read_text_csv(raw_dir / TRANSLATION_FILE, TRANSLATION_COLUMNS)
        _require_key(translation, "translation", ("product_category_name",))
        data.translation = translation
        data.audit["optional_translation"] = {
            "rows": len(translation), "sha256": sha256_file(raw_dir / TRANSLATION_FILE),
            "usage": "display_only; original category codes retained",
        }
    return data


def write_raw_database(
    data: ImportedData, destination: Path, analytical: pd.DataFrame | None = None,
    categorized: pd.DataFrame | None = None,
) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, filename = mkstemp(prefix=".olist-", suffix=".sqlite", dir=destination.parent)
    os.close(fd)
    temporary = Path(filename)
    try:
        with closing(sqlite3.connect(temporary)) as connection:
            for name, raw in data.raw_tables.items():
                table = raw.copy()
                if name == "order_reviews":
                    table.insert(0, "review_row_id", range(1, len(table) + 1))
                table.to_sql(f"raw_{name}", connection, index=False)
            connection.execute("CREATE UNIQUE INDEX raw_review_row_id ON raw_order_reviews(review_row_id)")
            if analytical is not None:
                analytical.to_sql("orders_analytical", connection, index=False)
                connection.execute("CREATE UNIQUE INDEX analytical_order_id ON orders_analytical(order_id)")
            if categorized is not None:
                categorized.to_sql("orders_categorized", connection, index=False)
                connection.execute("CREATE UNIQUE INDEX categorized_order_id ON orders_categorized(order_id)")
                connection.execute("CREATE VIEW P_delivery AS SELECT * FROM orders_categorized WHERE delivery_eligible = 1")
                connection.execute("CREATE VIEW P_review AS SELECT * FROM orders_categorized WHERE review_eligible = 1")
                connection.execute("CREATE VIEW P_review_after_delivery AS SELECT * FROM orders_categorized WHERE review_after_delivery_eligible = 1")
            connection.commit()
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)


def import_dataset(root: Path) -> dict:
    with project_lock(root):
        data = load_dataset(root)
        invalidate_active_run(root, "import")
        write_raw_database(data, root / "data" / "olist.sqlite")
        write_json(root / "outputs" / "quality.json", data.audit)
        return data.audit
