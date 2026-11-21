import sqlite3

import pandas as pd
import pytest

from olist_project.io import read_json
from olist_project.prepare import (
    RELATIONS, SCHEMAS, import_dataset, load_dataset, read_text_csv, validate_tables,
)
from olist_project.source import SOURCE_FILES


def test_valid_keys_relations_and_distinct_customer_identity(raw_tables):
    data = validate_tables(raw_tables)
    assert data.tables["customers"]["customer_unique_id"].nunique() == 1
    assert len(data.tables["customers"]) == 2
    assert data.tables["order_reviews"]["review_row_id"].tolist() == [1, 2]
    assert data.audit["sources"]["order_reviews"]["duplicate_review_ids"] == 1
    assert len(data.audit["relations"]) == 6
    assert all(relation["unmatched"] == 0 for relation in data.audit["relations"])
    assert data.audit["relations"][1]["max_children"] == 2
    assert data.audit["relations"][1]["parents_without_children"] == 1


def test_exact_duplicates_removed_only_from_working_tables(raw_tables):
    raw_tables["order_items"] = pd.concat([raw_tables["order_items"], raw_tables["order_items"].iloc[[0]]])
    data = validate_tables(raw_tables)
    assert len(data.raw_tables["order_items"]) == 3
    assert len(data.tables["order_items"]) == 2
    assert data.audit["sources"]["order_items"]["exact_duplicates"] == 1
    assert data.raw_tables["order_items"].iloc[0]["order_item_id"] == "01"
    assert data.tables["order_items"].iloc[0]["order_item_id"] == 1


def test_conflicting_primary_key_rejected(raw_tables):
    conflict = raw_tables["orders"].iloc[[0]].copy()
    conflict["order_status"] = "canceled"
    raw_tables["orders"] = pd.concat([raw_tables["orders"], conflict])
    with pytest.raises(ValueError, match="Konfliktní klíč orders"):
        validate_tables(raw_tables)


@pytest.mark.parametrize("name,key", [("order_items", "order_item_id"), ("order_payments", "payment_sequential")])
def test_normalized_sequence_key_collision_rejected(raw_tables, name, key):
    conflict = raw_tables[name].iloc[[0]].copy()
    conflict[key] = "0001"
    raw_tables[name] = pd.concat([raw_tables[name], conflict])
    with pytest.raises(ValueError, match=f"Konfliktní klíč {name}"):
        validate_tables(raw_tables)


@pytest.mark.parametrize("value", [None, "0", "-1", "1.5", "x", "9223372036854775808"])
def test_invalid_sequence_key_rejected(raw_tables, value):
    raw_tables["order_items"].loc[0, "order_item_id"] = value
    with pytest.raises(ValueError, match="Klíč order_items.order_item_id"):
        validate_tables(raw_tables)


@pytest.mark.parametrize("child,key,parent", RELATIONS)
@pytest.mark.parametrize("value", ["absent", None])
def test_invalid_foreign_key_rejected(raw_tables, child, key, parent, value):
    raw_tables[child].loc[0, key] = value
    with pytest.raises(ValueError, match=f"{child}.{key}"):
        validate_tables(raw_tables)


def test_missing_primary_key_rejected(raw_tables):
    raw_tables["customers"].loc[0, "customer_id"] = pd.NA
    with pytest.raises(ValueError, match="Chybí povinný klíč customers.customer_id"):
        validate_tables(raw_tables)


def test_schema_order_and_original_spelling_required(raw_tables):
    raw_tables["products"] = raw_tables["products"].rename(columns={"product_name_lenght": "product_name_length"})
    with pytest.raises(ValueError, match="Nesprávné schéma"):
        validate_tables(raw_tables)


def test_normalization_and_invalid_values_are_audited(raw_tables):
    raw_tables["orders"].loc[0, "order_approved_at"] = "2018-02-30 00:00:00"
    raw_tables["orders"].loc[1, "order_purchase_timestamp"] = "2018-01-01T12:00:00Z"
    raw_tables["customers"].loc[1, "customer_state"] = "XX"
    data = validate_tables(raw_tables)
    customers = data.tables["customers"]
    assert customers.loc[0, "customer_state"] == "SP"
    assert pd.isna(customers.loc[1, "customer_state"])
    assert customers["customer_zip_code_prefix"].tolist() == ["00123", "01234"]
    assert data.raw_tables["customers"].loc[0, "customer_state"] == " sp "
    stats = data.audit["sources"]["orders"]
    assert stats["invalid_values"]["order_approved_at"] == 1
    assert stats["invalid_values"]["order_purchase_timestamp"] == 1
    assert stats["missing"]["order_approved_at"] == 1
    assert pd.isna(data.tables["orders"].loc[0, "order_approved_at"])


def test_csv_preserves_literal_na_null_and_leading_zero(tmp_path):
    path = tmp_path / "values.csv"
    path.write_text("a,b,c,d\nNA,NULL,00123,\n", encoding="utf-8")
    table = read_text_csv(path, ("a", "b", "c", "d"))
    assert table.iloc[0, :3].tolist() == ["NA", "NULL", "00123"]
    assert pd.isna(table.iloc[0, 3])


def test_csv_accepts_utf8_bom_without_changing_column_names(tmp_path):
    path = tmp_path / "translation.csv"
    path.write_text("a,b\nx,y\n", encoding="utf-8-sig")
    assert read_text_csv(path, ("a", "b")).iloc[0].tolist() == ["x", "y"]


@pytest.mark.parametrize("text", [
    "a,a\nx,y\n", "b,a\nx,y\n", "a,b\nx\n", "a,b\nx,y,z\n",
    'a,b\n"unfinished,y\n', '"unfinished,b\n',
])
def test_malformed_csv_rejected(tmp_path, text):
    path = tmp_path / "wrong.csv"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        read_text_csv(path, ("a", "b"))


def test_import_writes_original_text_and_audit(dataset):
    audit = import_dataset(dataset)
    assert read_json(dataset / "outputs" / "quality.json") == audit
    with sqlite3.connect(dataset / "data" / "olist.sqlite") as connection:
        names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert names == {f"raw_{name}" for name in SCHEMAS}
        assert connection.execute("SELECT order_item_id, price FROM raw_order_items LIMIT 1").fetchone() == ("01", "0.29")
        assert connection.execute("SELECT customer_zip_code_prefix FROM raw_customers LIMIT 1").fetchone() == ("00123",)
        assert connection.execute("SELECT review_row_id FROM raw_order_reviews ORDER BY review_row_id").fetchall() == [(1,), (2,)]
    assert len(load_dataset(dataset).tables) == 7


def test_modified_source_does_not_replace_valid_database(dataset):
    import_dataset(dataset)
    database = dataset / "data" / "olist.sqlite"
    before = database.read_bytes()
    raw = dataset / "data" / "raw" / SOURCE_FILES["orders"]
    raw.write_bytes(raw.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="SHA-256"):
        import_dataset(dataset)
    assert database.read_bytes() == before
