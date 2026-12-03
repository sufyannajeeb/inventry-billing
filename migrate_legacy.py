"""One-time import of the old Tkinter app database into the new schema.

The old app stored sales in ``sales`` / ``sale_items`` tables. The new app uses
``bills`` / ``bill_items``, so the two databases must live in separate files.
This module copies the useful data across without touching the old database.
"""

import shutil
import sqlite3
from datetime import date, datetime, time
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from database import models  # noqa: F401  (registers every table)


def _legacy_rows(path, sql):
    try:
        connection = sqlite3.connect(str(path))
    except sqlite3.Error:
        return []
    connection.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in connection.execute(sql).fetchall()]
    except sqlite3.Error:
        return []
    finally:
        connection.close()


def _has_legacy_schema(path):
    columns = {
        row["name"] for row in _legacy_rows(path, "PRAGMA table_info(products)")
    }
    return {"sku", "cost", "stock"}.issubset(columns)


def _parse_created_at(value):
    if not value:
        return None
    try:
        return datetime.combine(date.fromisoformat(str(value)), time.min)
    except ValueError:
        return None


def migrate_legacy_db(legacy_path, new_path):
    """Copy the old database into a brand-new database file.

    Returns a small result dict. Nothing is migrated when the target already
    exists, so the new app's data is never overwritten.
    """
    legacy_path = Path(legacy_path)
    new_path = Path(new_path)

    if not legacy_path.is_file():
        return {"migrated": False, "reason": "legacy database not found"}
    if new_path.exists():
        return {"migrated": False, "reason": "new database already exists"}
    if not _has_legacy_schema(legacy_path):
        return {"migrated": False, "reason": "not an old-format database"}

    new_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{new_path.as_posix()}", future=True)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, future=True)
    session = Session()

    try:
        products = _legacy_rows(
            legacy_path, "SELECT * FROM products ORDER BY id"
        )
        product_ids = set()
        for row in products:
            product_id = row.get("id")
            if product_id is None:
                continue
            session.add(
                models.Product(
                    id=product_id,
                    name=row.get("name") or "Unnamed product",
                    barcode=(row.get("sku") or None),
                    price=float(row.get("price") or 0.0),
                    purchase_price=float(row.get("cost") or 0.0),
                    gst_percent=float(row.get("gst") or 0.0),
                    stock_quantity=int(round(float(row.get("stock") or 0.0))),
                    unit=row.get("unit") or "pcs",
                    is_active=True,
                )
            )
            product_ids.add(product_id)
        session.flush()

        sales = _legacy_rows(
            legacy_path,
            """
            SELECT s.*, p.name AS customer_name, p.phone AS customer_phone
            FROM sales s
            LEFT JOIN parties p ON p.id = s.party_id
            ORDER BY s.id
            """,
        )
        sale_items = _legacy_rows(
            legacy_path, "SELECT * FROM sale_items ORDER BY id"
        )
        items_by_sale = {}
        for item in sale_items:
            items_by_sale.setdefault(item.get("sale_id"), []).append(item)

        seen_numbers = set()
        migrated_bills = 0
        for sale in sales:
            items = items_by_sale.get(sale.get("id"), [])
            if not items:
                continue

            line_total = 0.0
            for item in items:
                quantity = int(round(float(item.get("qty") or 0.0)))
                price = float(item.get("price") or 0.0)
                amount = float(item.get("amount") or (quantity * price))
                line_total += amount

            number = sale.get("invoice_no") or f"INV-{sale['id']:05d}"
            if number in seen_numbers:
                number = f"{number}-{sale['id']}"
            seen_numbers.add(number)

            bill = models.Bill(
                bill_number=number,
                customer_name=sale.get("customer_name") or "Walk-in Customer",
                customer_phone=sale.get("customer_phone") or "",
                subtotal=line_total,
                total=line_total,
                created_at=_parse_created_at(sale.get("date")),
            )

            for item in items:
                quantity = int(round(float(item.get("qty") or 0.0)))
                if quantity <= 0:
                    continue
                price = float(item.get("price") or 0.0)
                amount = float(item.get("amount") or (quantity * price))
                product_id = item.get("product_id")
                bill.items.append(
                    models.BillItem(
                        product_id=product_id if product_id in product_ids else None,
                        product_name=item.get("name") or "Item",
                        quantity=quantity,
                        price=price,
                        line_total=amount,
                    )
                )
            session.add(bill)
            migrated_bills += 1

        settings = _legacy_rows(legacy_path, "SELECT * FROM settings")
        migrated_settings = 0
        for row in settings:
            key = row.get("key")
            if not key:
                continue
            value = row.get("value")
            if key == "logo_path" and value:
                logo = Path(value)
                if logo.is_file():
                    assets = new_path.parent / "assets"
                    assets.mkdir(parents=True, exist_ok=True)
                    copied = assets / logo.name
                    shutil.copy2(logo, copied)
                    value = str(copied)
            session.merge(models.Setting(key=key, value=value))
            migrated_settings += 1

        session.commit()
        return {
            "migrated": True,
            "products": len(products),
            "bills": migrated_bills,
            "settings": migrated_settings,
        }
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
        engine.dispose()
