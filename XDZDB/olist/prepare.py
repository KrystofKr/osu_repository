"""Připraví objednávkový pohled ze sedmi zdrojových tabulek Olistu.

Po ověření souborů v source.py se uchovají původní hodnoty pro SQLite
a pracovní tabulky pro výpočty. Notebook sestaví jeden řádek na přijatou
objednávku a předá jej do categories.py. Modul report.py jej používá
k uložení zdrojových a analytických vrstev do databáze.
"""

import csv
from contextlib import closing
from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext
import json
import os
from pathlib import Path
import sqlite3
from tempfile import mkstemp

import numpy as np
import pandas as pd

from .source import SOURCE_FILES, TRANSLATION_FILE, sha256_file, verify_sources


# Schéma zachovává názvy i pořadí polí z CSV. Používá je import, testy i zpráva.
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
    """Původní tabulky pro SQLite, vyčištěné tabulky pro výpočet a audit."""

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
    """Převede pořadový klíč před kontrolou jedinečnosti, aby 01 a 1 kolidovaly."""
    valid = values.str.fullmatch(r"[0-9]+", na=False)
    if not valid.all():
        raise ValueError(f"Klíč {label} musí obsahovat kladná celá čísla.")
    numbers = values.map(int)
    if not numbers.between(1, 2**63 - 1).all():
        raise ValueError(f"Klíč {label} musí být kladné celé číslo v rozsahu int64.")
    return numbers.astype("Int64")


def validate_tables(raw_tables: dict[str, pd.DataFrame]) -> ImportedData:
    """Ověří schémata a vazby a připraví pracovní kopie se správnými typy."""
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

        # Chybné časy, státy a PSČ evidujeme v auditu jako neznámé hodnoty.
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

    # Vazby se ověřují nad vyčištěnými tabulkami, které použije analytický join.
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
    """Načte ověřené CSV a přidá do auditu jejich původ a kontrolní součty."""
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
            "usage": "For display only. Original category codes are retained.",
        }
    return data


def write_raw_database(
    data: ImportedData, destination: Path, analytical: pd.DataFrame | None = None,
    categorized: pd.DataFrame | None = None,
) -> None:
    """Uloží databázi se zdrojovými tabulkami a dostupnými analytickými vrstvami."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, filename = mkstemp(prefix=".olist-", suffix=".sqlite", dir=destination.parent)
    os.close(fd)
    temporary = Path(filename)
    try:
        # Předchozí databázi nahradíme až po úplném zápisu a potvrzení transakce.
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
                # Populace sdílejí jeden uložený pohled a liší se podmínkou způsobilosti.
                connection.execute("CREATE VIEW P_delivery AS SELECT * FROM orders_categorized WHERE delivery_eligible = 1")
                connection.execute("CREATE VIEW P_review AS SELECT * FROM orders_categorized WHERE review_eligible = 1")
                connection.execute("CREATE VIEW P_review_after_delivery AS SELECT * FROM orders_categorized WHERE review_after_delivery_eligible = 1")
            connection.commit()
        temporary.replace(destination)
    finally:
        temporary.unlink(missing_ok=True)



# Věcné atributy použitelné v analýze. Identifikátory a příznaky kvality jsou zvlášť.
DATA_ATTRIBUTES = (
    "order_status", "purchase_year", "purchase_month", "purchase_weekday", "customer_state",
    "approval_hours", "dispatch_days", "delivery_days", "promised_days", "delay_days",
    "item_count", "product_count", "seller_count", "category_count", "goods_value",
    "freight_value", "freight_ratio", "mean_item_price", "max_item_price", "main_category",
    "main_category_share", "total_weight_g", "mean_item_volume_cm3", "mean_product_photos",
    "cross_state_item_share", "payment_value", "payment_record_count", "main_payment_type",
    "max_installments", "payment_type_count", "review_score", "low_rating", "review_lag_days",
)
QUALITY_FLAGS = (
    "no_items", "no_payment", "no_selected_review", "review_before_delivery",
    "approval_before_purchase", "carrier_before_purchase", "delivery_before_purchase",
    "carrier_before_approval", "delivery_before_carrier", "delivery_before_approval",
    "payment_mismatch", "incomplete_item_prices", "incomplete_item_freight", "unknown_payment_value",
)
MONEY_COLUMNS = ("goods_value_cents", "freight_value_cents", "payment_value_cents")
COUNT_COLUMNS = (
    "purchase_year", "purchase_month", "purchase_weekday", "dispatch_days", "delivery_days",
    "promised_days", "delay_days", "item_count", "product_count", "seller_count", "category_count",
    "payment_record_count", "max_installments", "payment_type_count", "review_score", "review_lag_days",
)


@dataclass
class AnalyticalData:
    """Objednávkový pohled a audit od načtení až po kontrolu agregací."""

    orders: pd.DataFrame
    audit: dict


def parse_centavos(value) -> int | None:
    """Převede BRL na celé centavos, například 0,29 BRL na 29."""
    if pd.isna(value):
        return None
    try:
        amount = Decimal(str(value))
        if not amount.is_finite():
            raise ValueError("částka musí být konečná")
        with localcontext() as context:
            context.prec = max(28, len(amount.as_tuple().digits) + 3)
            cents = amount * 100
        if cents != cents.to_integral_value():
            raise ValueError("částka obsahuje necelé centavos")
        number = int(cents)
        if not -(2**63) <= number < 2**63:
            raise ValueError("částka je mimo rozsah int64")
        return number
    except (InvalidOperation, ValueError, OverflowError) as error:
        raise ValueError(f"Neplatná peněžní částka {value!r}: {error}") from error


def _money(values: pd.Series) -> pd.Series:
    return pd.Series([parse_centavos(value) for value in values], index=values.index, dtype="Int64")


def _numeric(values: pd.Series, *, integer=False, positive=False) -> tuple[pd.Series, int]:
    """Označí neplatná měření jako neznámá a vrátí jejich počet pro audit."""
    if integer:
        numbers = []
        for value in values:
            number = None
            if not pd.isna(value):
                try:
                    exact = Decimal(str(value))
                    if exact.is_finite() and exact == exact.to_integral_value():
                        if (1 if positive else 0) <= exact < 2**63:
                            number = int(exact)
                except InvalidOperation:
                    pass
            numbers.append(number)
        parsed = pd.Series(numbers, index=values.index, dtype="Int64")
        return parsed, int((values.notna() & parsed.isna()).sum())
    parsed = pd.to_numeric(values, errors="coerce").astype("Float64")
    valid = pd.Series(np.isfinite(parsed.to_numpy(dtype=float, na_value=np.nan)), index=values.index)
    valid &= (parsed > 0 if positive else parsed >= 0).fillna(False)
    invalid = int((values.notna() & ~valid).sum())
    result = parsed.where(valid)
    return result, invalid


def _complete(grouped, column: str, operation: str) -> pd.Series:
    """Vypočítá agregaci, jen když mají hodnotu všechny řádky objednávky."""
    values = grouped[column]
    complete = values.count().eq(grouped.size())
    if operation == "sum" and pd.api.types.is_integer_dtype(values.obj.dtype):
        # Python celá čísla neobalí přetečený finanční součet zpět do int64.
        exact = grouped.obj.assign(_exact=grouped.obj[column].astype(object))
        totals = exact.groupby("order_id", sort=True)["_exact"].sum(min_count=1).where(complete)
        if not totals.dropna().between(-(2**63), 2**63 - 1).all():
            raise ValueError(f"Součet {column} je mimo rozsah int64.")
        return totals.astype("Int64")
    result = getattr(values, operation)().where(complete)
    if pd.api.types.is_numeric_dtype(result.dtype):
        result = result.where(np.isfinite(result.to_numpy(dtype=float, na_value=np.nan)))
    return result


def _exact_sum(values: pd.Series) -> int:
    return sum(int(value) for value in values.dropna())


def _main_code(table: pd.DataFrame, code: str, amount: str) -> tuple[pd.Series, pd.Series]:
    """Vybere kód podle nejvyššího součtu, při shodě podle pořadí kódů."""
    grouped = table.groupby("order_id", sort=True)
    complete = grouped[code].count().eq(grouped.size()) & grouped[amount].count().eq(grouped.size())
    totals = table.groupby(["order_id", code], as_index=False, sort=True)[amount].sum()
    winners = totals.sort_values(
        ["order_id", amount, code], ascending=[True, False, True], kind="stable"
    ).drop_duplicates("order_id").set_index("order_id")
    return winners[code].reindex(complete.index).where(complete), winners[amount].reindex(complete.index).where(complete)


def _item_aggregates(data: ImportedData, audit: dict) -> tuple[pd.DataFrame, list[str]]:
    """Spočítá položkové atributy podle order_id a vrátí ID z karantény."""
    items = data.tables["order_items"].copy()
    items["_price"] = _money(items["price"])
    items["_freight"] = _money(items["freight_value"])
    # Záporná položková částka vyřadí celou objednávku. Audit uchová i její součty.
    bad = (items["_price"] < 0) | (items["_freight"] < 0)
    excluded = sorted(items.loc[bad.fillna(False), "order_id"].unique().tolist())
    quarantined = items[items["order_id"].isin(excluded)]
    audit["quarantine"] = {
        "orders": len(excluded), "order_ids": excluded,
        "price_cents": _exact_sum(quarantined["_price"]),
        "freight_value_cents": _exact_sum(quarantined["_freight"]),
        "reason": "negative_item_price_or_freight",
    }
    items = items[~items["order_id"].isin(excluded)].copy()
    products = data.tables["products"].copy()
    audit["invalid_products"] = {}
    for column in SCHEMAS["products"][2:]:
        integer = column in ("product_name_lenght", "product_description_lenght", "product_photos_qty")
        products[column], invalid = _numeric(products[column], integer=integer, positive=not integer)
        audit["invalid_products"][column] = invalid
    products["_volume"] = products["product_length_cm"] * products["product_height_cm"] * products["product_width_cm"]
    products["_volume"] = products["_volume"].where(np.isfinite(products["_volume"].to_numpy(dtype=float, na_value=np.nan)))
    # K položce přidáme jeden produkt, prodejce a stát zákazníka, aby se ceny nenásobily.
    items = items.merge(products, on="product_id", how="left", validate="many_to_one")
    items = items.merge(
        data.tables["sellers"][["seller_id", "seller_state"]],
        on="seller_id", how="left", validate="many_to_one",
    )
    locations = data.tables["orders"][["order_id", "customer_id"]].merge(
        data.tables["customers"][["customer_id", "customer_state"]],
        on="customer_id", how="left", validate="many_to_one",
    )
    items = items.merge(locations[["order_id", "customer_state"]], on="order_id", how="left", validate="many_to_one")
    items["_cross_state"] = (items["seller_state"] != items["customer_state"]).astype("Float64")
    grouped = items.groupby("order_id", sort=True)
    result = pd.DataFrame({"item_count": grouped.size().astype("Int64")})
    result["product_count"] = grouped["product_id"].nunique()
    result["seller_count"] = grouped["seller_id"].nunique()
    result["category_count"] = grouped["product_category_name"].nunique().where(
        grouped["product_category_name"].count().eq(grouped.size())
    )
    result["goods_value_cents"] = _complete(grouped, "_price", "sum")
    result["freight_value_cents"] = _complete(grouped, "_freight", "sum")
    result["goods_value"] = result["goods_value_cents"] / 100
    result["freight_value"] = result["freight_value_cents"] / 100
    # Podíl dopravného a hlavní kategorie vyžaduje známou kladnou cenu zboží.
    positive_goods = result["goods_value"].where(result["goods_value"] > 0)
    result["freight_ratio"] = result["freight_value"] / positive_goods
    result["mean_item_price"] = result["goods_value"] / result["item_count"]
    result["max_item_price"] = _complete(grouped, "_price", "max") / 100
    result["main_category"], main_value = _main_code(items, "product_category_name", "_price")
    result["main_category_share"] = (main_value / 100) / positive_goods
    result["total_weight_g"] = _complete(grouped, "product_weight_g", "sum")
    result["mean_item_volume_cm3"] = _complete(grouped, "_volume", "mean")
    result["mean_product_photos"] = _complete(grouped, "product_photos_qty", "mean")
    result["cross_state_item_share"] = _complete(grouped, "_cross_state", "mean")
    result["incomplete_item_prices"] = grouped["_price"].count().lt(grouped.size())
    result["incomplete_item_freight"] = grouped["_freight"].count().lt(grouped.size())
    # Součty srovnáváme na stejných úplných objednávkách před agregací i po ní.
    audit["financial_reconciliation"] = {}
    for raw_column, total_column, label in (
        ("_price", "goods_value_cents", "price_cents"),
        ("_freight", "freight_value_cents", "freight_value_cents"),
    ):
        complete_orders = result.index[result[total_column].notna()]
        complete_rows = items["order_id"].isin(complete_orders)
        before = _exact_sum(items.loc[complete_rows, raw_column])
        after = _exact_sum(result[total_column])
        if before != after:
            raise ValueError(f"Agregace změnila finanční součet {label}.")
        audit["financial_reconciliation"][label] = {
            "before": before, "after": after, "difference": after - before,
            "known_in_incomplete_orders": _exact_sum(items.loc[~complete_rows, raw_column]),
        }
    return result, excluded


def _payment_aggregates(data: ImportedData, audit: dict) -> pd.DataFrame:
    """Připraví částku, typ platby a splátky v jednom řádku na objednávku."""
    payments = data.tables["order_payments"].copy()
    values = _money(payments["payment_value"])
    negative = values.lt(0).fillna(False)
    audit["negative_payment_rows"] = int(negative.sum())
    # Záporná platba zůstane evidovaná jako neznámá částka.
    payments["_value"] = values.mask(negative)
    payments["_installments"], audit["invalid_installments"] = _numeric(
        payments["payment_installments"], integer=True
    )
    audit["zero_installments"] = int(payments["_installments"].eq(0).sum())
    grouped = payments.groupby("order_id", sort=True)
    result = pd.DataFrame({"payment_record_count": grouped.size().astype("Int64")})
    result["payment_value_cents"] = _complete(grouped, "_value", "sum")
    result["payment_value"] = result["payment_value_cents"] / 100
    result["main_payment_type"], _ = _main_code(payments, "payment_type", "_value")
    result["max_installments"] = _complete(grouped, "_installments", "max")
    result["payment_type_count"] = grouped["payment_type"].nunique().where(
        grouped["payment_type"].count().eq(grouped.size())
    )
    result["unknown_payment_value"] = grouped["_value"].count().lt(grouped.size())
    return result


def _selected_reviews(data: ImportedData, audit: dict) -> pd.DataFrame:
    """Vybere poslední odpověď se známým časem a potom ověří její skóre."""
    reviews = data.tables["order_reviews"].copy()
    raw = data.raw_tables["order_reviews"]
    canonical = {
        index: json.dumps(
            {column: None if pd.isna(value) else str(value) for column, value in zip(raw.columns, row)},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        )
        for index, row in enumerate(raw.itertuples(index=False, name=None), start=1)
    }
    audit["review_selection"] = {
        "missing_answer_time": int(reviews["review_answer_timestamp"].isna().sum()),
        "conflicting_timestamp_rows": int(reviews.loc[reviews["review_answer_timestamp"].notna()].duplicated(
            ["order_id", "review_answer_timestamp"], keep=False
        ).sum()),
    }
    reviews["_canonical"] = reviews["review_row_id"].map(canonical)
    reviews["_review_id"] = reviews["review_id"].fillna("")
    # Při shodě času rozhodne review_id a potom kanonický zápis původního řádku.
    selected = reviews[reviews["review_answer_timestamp"].notna()].sort_values(
        ["review_answer_timestamp", "_review_id", "_canonical"], kind="stable"
    ).drop_duplicates("order_id", keep="last").copy()
    score, _ = _numeric(selected["review_score"], integer=True, positive=True)
    invalid = score.isna() | ~score.between(1, 5)
    audit["invalid_selected_scores"] = int((selected["review_score"].notna() & invalid).sum())
    selected["review_score"] = score.mask(invalid)
    selected = selected.rename(columns={"review_row_id": "selected_review_row_id", "review_id": "selected_review_id"})
    return selected.set_index("order_id")[[
        "selected_review_row_id", "selected_review_id", "review_score", "review_answer_timestamp",
    ]]


def _calendar_days(end: pd.Series, start: pd.Series, *, signed=False, calendar_only=False) -> pd.Series:
    """Spočítá rozdíl dat a podle významu atributu ověří pořadí událostí."""
    result = (end.dt.normalize() - start.dt.normalize()).dt.days.astype("Int64")
    if not signed:
        valid = result.ge(0) if calendar_only else end.ge(start)
        result = result.where(valid)
    return result


def build_analytical(data: ImportedData) -> AnalyticalData:
    """Sestaví jeden řádek na přijatou objednávku a zkontroluje jedinečné ID."""
    audit = deepcopy(data.audit)
    audit["scope"] = "orders_analytical"
    items, excluded = _item_aggregates(data, audit)
    payments = _payment_aggregates(data, audit)
    reviews = _selected_reviews(data, audit)
    orders = data.tables["orders"].copy()
    orders = orders[~orders["order_id"].isin(excluded)]
    orders = orders.merge(
        data.tables["customers"][["customer_id", "customer_unique_id", "customer_state"]],
        on="customer_id", how="left", validate="many_to_one",
    ).set_index("order_id")
    # Přímé spojení 2 položek se 2 platbami vytvoří 4 řádky. Agregáty už mají 1 řádek na ID.
    for aggregated in (items, payments, reviews):
        orders = orders.join(aggregated, how="left", validate="one_to_one")
    orders["order_status"] = orders["order_status"].str.strip()
    purchase = orders["order_purchase_timestamp"]
    approval = orders["order_approved_at"]
    carrier = orders["order_delivered_carrier_date"]
    delivery = orders["order_delivered_customer_date"]
    promise = orders["order_estimated_delivery_date"]
    answer = orders["review_answer_timestamp"]
    orders["purchase_year"] = purchase.dt.year
    orders["purchase_month"] = purchase.dt.month
    orders["purchase_weekday"] = purchase.dt.dayofweek
    # Schválení měříme v hodinách. Doručení a zpoždění jsou rozdíly kalendářních dat.
    hours = (approval - purchase).dt.total_seconds() / 3600
    orders["approval_hours"] = hours.where(hours.ge(0))
    orders["dispatch_days"] = _calendar_days(carrier, purchase)
    orders["delivery_days"] = _calendar_days(delivery, purchase)
    orders["promised_days"] = _calendar_days(promise, purchase, calendar_only=True)
    orders["delay_days"] = _calendar_days(delivery, promise, signed=True)
    orders["review_lag_days"] = _calendar_days(answer, delivery)
    # Neznámé skóre zůstává neznámé, aby se v AO1 nezapočítalo jako vyšší hodnocení.
    orders["low_rating"] = pd.Series(pd.NA, index=orders.index, dtype="string")
    orders.loc[orders["review_score"].between(1, 2).fillna(False), "low_rating"] = "ano"
    orders.loc[orders["review_score"].between(3, 5).fillna(False), "low_rating"] = "ne"

    # Příznaky popisují kvalitu vstupů a slouží k auditu objednávkového pohledu.
    orders["no_items"] = orders["item_count"].isna()
    orders["payment_record_count"] = orders["payment_record_count"].fillna(0)
    orders["no_payment"] = orders["payment_record_count"].eq(0)
    orders["no_selected_review"] = orders["selected_review_row_id"].isna()
    for flag, later, earlier in (
        ("review_before_delivery", answer, delivery),
        ("approval_before_purchase", approval, purchase),
        ("carrier_before_purchase", carrier, purchase),
        ("delivery_before_purchase", delivery, purchase),
        ("carrier_before_approval", carrier, approval),
        ("delivery_before_carrier", delivery, carrier),
        ("delivery_before_approval", delivery, approval),
    ):
        orders[flag] = later.lt(earlier)
    difference = (
        orders["payment_value_cents"].astype(object)
        - orders["goods_value_cents"].astype(object)
        - orders["freight_value_cents"].astype(object)
    )
    # Nesoulad je absolutní rozdíl platby a ceny s dopravou větší než jeden centavo.
    orders["payment_mismatch"] = difference.abs().gt(1).fillna(False)
    for column in QUALITY_FLAGS:
        orders[column] = orders[column].fillna(False).astype(bool)
    for column in (*COUNT_COLUMNS, *MONEY_COLUMNS, "selected_review_row_id"):
        orders[column] = orders[column].astype("Int64")
    for column in ("order_status", "customer_state", "main_category", "main_payment_type", "low_rating"):
        orders[column] = orders[column].astype("string")
    columns = [
        "order_id", "customer_id", "customer_unique_id", *DATA_ATTRIBUTES,
        *TIME_COLUMNS["orders"], "selected_review_row_id", "selected_review_id",
        "review_answer_timestamp", *MONEY_COLUMNS, *QUALITY_FLAGS,
    ]
    orders = orders.reset_index()[columns].sort_values("order_id").reset_index(drop=True)
    if orders["order_id"].isna().any() or not orders["order_id"].is_unique:
        raise ValueError("Analytický pohled musí mít právě jeden unikátní řádek na objednávku.")
    audit["quality_flags"] = {flag: int(orders[flag].sum()) for flag in QUALITY_FLAGS}
    audit["view"] = {
        "rows": len(orders), "data_attributes": len(DATA_ATTRIBUTES), "unique_order_id": True,
        "missing_attributes": {column: int(orders[column].isna().sum()) for column in DATA_ATTRIBUTES},
    }
    return AnalyticalData(orders, audit)
