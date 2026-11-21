from pathlib import Path

import pandas as pd
import pytest

from olist_project.io import sha256_file, write_json
from olist_project.prepare import SCHEMAS
from olist_project import source


@pytest.fixture
def raw_tables():
    def table(name, rows):
        return pd.DataFrame(
            [{column: row.get(column, "") for column in SCHEMAS[name]} for row in rows],
            columns=SCHEMAS[name], dtype="string",
        ).replace("", pd.NA)

    return {
        "orders": table("orders", [
            {"order_id": "o1", "customer_id": "c1", "order_status": "delivered",
             "order_purchase_timestamp": "2018-01-01 12:00:00"},
            {"order_id": "o2", "customer_id": "c2", "order_status": "canceled"},
        ]),
        "customers": table("customers", [
            {"customer_id": "c1", "customer_unique_id": "person1", "customer_state": " sp ",
             "customer_zip_code_prefix": "00123"},
            {"customer_id": "c2", "customer_unique_id": "person1", "customer_state": "RJ",
             "customer_zip_code_prefix": "1234"},
        ]),
        "order_items": table("order_items", [
            {"order_id": "o1", "order_item_id": "01", "product_id": "p1", "seller_id": "s1", "price": "0.29"},
            {"order_id": "o1", "order_item_id": "2", "product_id": "p1", "seller_id": "s1"},
        ]),
        "products": table("products", [{"product_id": "p1", "product_category_name": "NA"}]),
        "sellers": table("sellers", [{"seller_id": "s1", "seller_state": "RJ", "seller_zip_code_prefix": "00123"}]),
        "order_payments": table("order_payments", [
            {"order_id": "o1", "payment_sequential": "1", "payment_type": "credit_card", "payment_value": "0.29"},
        ]),
        "order_reviews": table("order_reviews", [
            {"review_id": "r1", "order_id": "o1", "review_score": "5"},
            {"review_id": "r1", "order_id": "o2", "review_score": "1"},
        ]),
    }


@pytest.fixture
def dataset(tmp_path: Path, raw_tables, monkeypatch):
    raw_dir = tmp_path / "data" / "raw"
    raw_dir.mkdir(parents=True)
    hashes = {}
    for name, table in raw_tables.items():
        filename = source.SOURCE_FILES[name]
        path = raw_dir / filename
        table.to_csv(path, index=False)
        hashes[filename] = sha256_file(path)
    monkeypatch.setattr(source, "FILE_HASHES", hashes)
    write_json(raw_dir / "source.json", {
        "version": 2, "archive_sha256": source.ARCHIVE_SHA256, "files": hashes,
    })
    return tmp_path
