"""Společné malé vstupy pro testy importu, agregací a exportu zprávy.

Schémata přebíráme z prepare.py. Fixture dataset připraví místní CSV
a manifest pro source.py. Fixture analytical_tables doplní údaje pro
ruční ověření výsledků v test_data.py a test_report.py.
"""

from datetime import datetime, timedelta
from pathlib import Path


import pandas as pd
import pytest

from olist.source import sha256_file, write_json
from olist.prepare import SCHEMAS
from olist import source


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
             "order_purchase_timestamp": "2018-01-01 12:00:00",
             "order_delivered_customer_date": "2018-01-05 10:00:00",
             "order_estimated_delivery_date": "2018-01-06 00:00:00"},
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
            {"review_id": "r1", "order_id": "o1", "review_score": "5",
             "review_answer_timestamp": "2018-01-06 10:00:00"},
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


@pytest.fixture
def analytical_tables(raw_tables):
    """Vytvoří objednávku o1 se dvěma položkami i dvěma platbami."""
    raw_tables["orders"].loc[0, [
        "order_approved_at", "order_delivered_carrier_date",
        "order_delivered_customer_date", "order_estimated_delivery_date",
    ]] = ["2018-01-01 13:00:00", "2018-01-02 11:00:00", "2018-01-05 10:00:00", "2018-01-06 00:00:00"]
    raw_tables["order_items"]["price"] = ["0.29", "0.71"]
    raw_tables["order_items"]["freight_value"] = ["0.10", "0.20"]
    raw_tables["order_items"]["product_id"] = ["p1", "p2"]
    raw_tables["order_items"]["seller_id"] = ["s1", "s2"]
    raw_tables["products"] = pd.DataFrame([
        ["p1", "alpha", "10", "20", "2", "100", "2", "3", "4"],
        ["p2", "beta", "10", "20", "4", "200", "1", "2", "3"],
    ], columns=SCHEMAS["products"], dtype="string")
    raw_tables["sellers"] = pd.DataFrame([
        ["s1", "00123", "city", "SP"], ["s2", "00123", "city", "RJ"],
    ], columns=SCHEMAS["sellers"], dtype="string")
    raw_tables["order_payments"] = pd.DataFrame([
        ["o1", "1", "credit_card", "2", "0.60"], ["o1", "2", "voucher", "0", "0.70"],
    ], columns=SCHEMAS["order_payments"], dtype="string")
    raw_tables["order_reviews"].loc[0, ["review_score", "review_answer_timestamp"]] = ["2", "2018-01-06 10:00:00"]
    return raw_tables
