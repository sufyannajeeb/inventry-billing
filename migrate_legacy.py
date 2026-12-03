"""Import the old Tkinter database into the new schema.

The old app stored sales in ``sales`` / ``sale_items`` and stock purchases in
``purchases`` / ``purchase_items``. The new app uses ``bills`` / ``bill_items``
and its own ``purchases`` tables, so the two databases live in separate files.

The import is versioned and safe to run on every production build:

* a brand-new database receives all products, parties, bills, purchases,
  payments and settings;
* an older migrated database receives the sections it is missing and has its
  bills enriched with the old paid / tax / discount values;
* once the import version is stored, later builds leave the database alone.

The old database is only ever read.
"""

import shutil
import sqlite3
from datetime import date, datetime, time
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from database import models  # noqa: F401  (registers every table)
from database.schema import ensure_schema

IMPORT_VERSION = "3"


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


def _number(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _unique(existing, candidate):
    candidate = (candidate or "").strip() or "ROW"
    if candidate not in existing:
        existing.add(candidate)
        return candidate
    index = 2
    while f"{candidate}-{index}" in existing:
        index += 1
    unique = f"{candidate}-{index}"
    existing.add(unique)
    return unique


def _import_products(session, legacy_path):
    """Upsert products and return {legacy_id: new_id}."""
    rows = _legacy_rows(legacy_path, "SELECT * FROM products ORDER BY id")
    target = session.query(models.Product).all()
    by_id = {product.id: product for product in target}
    by_barcode = {
        product.barcode: product for product in target if product.barcode
    }
    by_name = {product.name.casefold(): product for product in target}

    mapping = {}
    imported = 0
    for row in rows:
        legacy_id = row.get("id")
        if legacy_id is None:
            continue
        barcode = (row.get("sku") or "").strip() or None
        name = (row.get("name") or "").strip() or "Unnamed product"
        reorder_level = int(round(_number(row.get("reorder"), 5)))
        product = (
            by_id.get(legacy_id)
            or by_barcode.get(barcode)
            or by_name.get(name.casefold())
        )
        if product is None:
            product = models.Product(
                name=name,
                barcode=barcode,
                price=_number(row.get("price")),
                purchase_price=_number(row.get("cost")),
                gst_percent=_number(row.get("gst")),
                stock_quantity=int(round(_number(row.get("stock")))),
                reorder_level=reorder_level,
                unit=row.get("unit") or "pcs",
                is_active=True,
            )
            session.add(product)
            session.flush()
            imported += 1
            by_id[product.id] = product
            if product.barcode:
                by_barcode[product.barcode] = product
            by_name[product.name.casefold()] = product
        else:
            # Backfill the reorder level on databases migrated before the
            # column existed, without touching prices or stock.
            if row.get("reorder") is not None:
                product.reorder_level = reorder_level
        mapping[legacy_id] = product.id
    return mapping, imported


def _import_parties(session, legacy_path):
    """Upsert customers/suppliers and return {legacy_id: new_id}."""
    rows = _legacy_rows(legacy_path, "SELECT * FROM parties ORDER BY id")
    target = session.query(models.Party).all()
    by_key = {(p.kind, p.name.casefold()): p for p in target}

    mapping = {}
    imported = 0
    for row in rows:
        legacy_id = row.get("id")
        if legacy_id is None:
            continue
        kind = (row.get("kind") or "customer").strip() or "customer"
        name = (row.get("name") or "").strip() or "Unnamed"
        party = by_key.get((kind, name.casefold()))
        if party is None:
            party = models.Party(
                kind=kind,
                name=name,
                phone=(row.get("phone") or "").strip(),
                address=(row.get("address") or "").strip(),
                gstin=(row.get("gstin") or "").strip(),
            )
            session.add(party)
            session.flush()
            imported += 1
            by_key[(kind, name.casefold())] = party
        mapping[legacy_id] = party.id
    return mapping, imported


def _bill_rows(legacy_path):
    return _legacy_rows(
        legacy_path,
        """
        SELECT s.*, p.name AS customer_name, p.phone AS customer_phone
        FROM sales s
        LEFT JOIN parties p ON p.id = s.party_id
        ORDER BY s.id
        """,
    )


def _import_bills(session, legacy_path, product_map, party_map):
    sales = _bill_rows(legacy_path)
    sale_items = _legacy_rows(
        legacy_path, "SELECT * FROM sale_items ORDER BY id"
    )
    items_by_sale = {}
    for item in sale_items:
        items_by_sale.setdefault(item.get("sale_id"), []).append(item)

    existing_numbers = {
        number for (number,) in session.query(models.Bill.bill_number).all()
    }
    bills_by_number = {
        bill.bill_number: bill for bill in session.query(models.Bill).all()
    }
    product_ids = set(product_map.values())

    mapping = {}
    inserted = 0
    updated = 0
    for sale in sales:
        legacy_id = sale.get("id")
        if legacy_id is None:
            continue
        items = items_by_sale.get(legacy_id, [])
        if not items:
            continue

        line_total = sum(
            _number(item.get("amount"), _number(item.get("qty")) * _number(item.get("price")))
            for item in items
        )
        subtotal = _number(sale.get("subtotal"), line_total)
        tax = _number(sale.get("tax"))
        discount = _number(sale.get("discount"))
        total = _number(sale.get("total"), subtotal + tax - discount)
        paid = _number(sale.get("paid"), total)

        number = (sale.get("invoice_no") or "").strip()
        bill = bills_by_number.get(number) if number else None
        if bill is None:
            number = _unique(existing_numbers, number or f"INV-{legacy_id:05d}")
            bill = models.Bill(bill_number=number)
            session.add(bill)
            bills_by_number[number] = bill
            inserted += 1
        else:
            updated += 1

        party_id = party_map.get(sale.get("party_id"))
        bill.party_id = bill.party_id or party_id
        bill.customer_name = (
            bill.customer_name
            or sale.get("customer_name")
            or "Walk-in Customer"
        )
        bill.customer_phone = (
            bill.customer_phone or sale.get("customer_phone") or ""
        )
        bill.subtotal = subtotal
        bill.tax = tax
        bill.discount = discount
        bill.total = total
        bill.paid = paid
        bill.payment_mode = sale.get("mode") or bill.payment_mode or "Cash"
        bill.created_at = bill.created_at or _parse_created_at(sale.get("date"))
        session.flush()

        mapping[legacy_id] = bill.id
        if bill.items:
            continue

        for item in items:
            quantity = int(round(_number(item.get("qty"))))
            if quantity <= 0:
                continue
            price = _number(item.get("price"))
            amount = _number(item.get("amount"), quantity * price)
            product_id = product_map.get(item.get("product_id"))
            bill.items.append(
                models.BillItem(
                    product_id=product_id if product_id in product_ids else None,
                    product_name=item.get("name") or "Item",
                    quantity=quantity,
                    price=price,
                    line_total=amount,
                )
            )
    return mapping, inserted, updated


def _import_purchases(session, legacy_path, product_map, party_map):
    existing_count = session.query(models.Purchase.id).first()
    if existing_count:
        return {}, 0

    rows = _legacy_rows(legacy_path, "SELECT * FROM purchases ORDER BY id")
    items = _legacy_rows(
        legacy_path, "SELECT * FROM purchase_items ORDER BY id"
    )
    items_by_purchase = {}
    for item in items:
        items_by_purchase.setdefault(item.get("purchase_id"), []).append(item)

    existing_numbers = {
        number for (number,) in session.query(models.Purchase.purchase_number).all()
    }
    product_ids = set(product_map.values())

    mapping = {}
    imported = 0
    for row in rows:
        legacy_id = row.get("id")
        if legacy_id is None:
            continue
        line_items = items_by_purchase.get(legacy_id, [])
        if not line_items:
            continue

        line_total = sum(
            _number(
                item.get("amount"),
                _number(item.get("qty")) * _number(item.get("cost")),
            )
            for item in line_items
        )
        subtotal = _number(row.get("subtotal"), line_total)
        tax = _number(row.get("tax"))
        total = _number(row.get("total"), subtotal + tax)
        reference = (row.get("bill_no") or "").strip()
        number = _unique(
            existing_numbers,
            reference or f"PUR-{legacy_id:05d}",
        )
        purchase = models.Purchase(
            purchase_number=number,
            party_id=party_map.get(row.get("party_id")),
            subtotal=subtotal,
            tax=tax,
            discount=0.0,
            total=total,
            paid=_number(row.get("paid"), total),
            payment_mode="Cash",
            reference=reference,
            created_at=_parse_created_at(row.get("date")),
        )
        for item in line_items:
            quantity = int(round(_number(item.get("qty"))))
            if quantity <= 0:
                continue
            cost = _number(item.get("cost"))
            amount = _number(item.get("amount"), quantity * cost)
            product_id = product_map.get(item.get("product_id"))
            purchase.items.append(
                models.PurchaseItem(
                    product_id=product_id if product_id in product_ids else None,
                    product_name=item.get("name") or "Item",
                    quantity=quantity,
                    cost=cost,
                    gst_percent=_number(item.get("gst")),
                    line_total=amount,
                )
            )
        session.add(purchase)
        session.flush()
        mapping[legacy_id] = purchase.id
        imported += 1
    return mapping, imported


def _import_payments(session, legacy_path, sale_map, purchase_map):
    if session.query(models.Payment.id).first():
        return 0
    rows = _legacy_rows(legacy_path, "SELECT * FROM payments ORDER BY id")
    imported = 0
    for row in rows:
        kind = (row.get("kind") or "").strip()
        ref_id = row.get("ref_id")
        mapped = (
            sale_map.get(ref_id) if kind == "sale" else purchase_map.get(ref_id)
        )
        if not mapped:
            continue
        session.add(
            models.Payment(
                kind=kind,
                ref_id=mapped,
                amount=_number(row.get("amount")),
                mode=row.get("mode") or "Cash",
                note=row.get("note") or "",
                created_at=_parse_created_at(row.get("date")),
            )
        )
        imported += 1
    return imported


def _import_settings(session, legacy_path, new_path):
    rows = _legacy_rows(legacy_path, "SELECT * FROM settings")
    target = {row.key: row for row in session.query(models.Setting).all()}
    imported = 0
    for row in rows:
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
        if key in target:
            continue
        session.add(models.Setting(key=key, value=value))
        imported += 1
    return imported


def migrate_legacy_db(legacy_path, new_path):
    """Import or upgrade a database, returning a small result dictionary."""
    legacy_path = Path(legacy_path)
    new_path = Path(new_path)

    if not legacy_path.is_file():
        return {"migrated": False, "reason": "legacy database not found"}
    if not _has_legacy_schema(legacy_path):
        return {"migrated": False, "reason": "not an old-format database"}

    new_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{new_path.as_posix()}", future=True)
    Base.metadata.create_all(engine)
    ensure_schema(engine)
    Session = sessionmaker(bind=engine, future=True)
    session = Session()

    try:
        version_row = (
            session.query(models.Setting)
            .filter(models.Setting.key == "legacy_import_version")
            .first()
        )
        if version_row and _number(version_row.value) >= int(IMPORT_VERSION):
            return {"migrated": False, "reason": "already imported"}

        product_map, products = _import_products(session, legacy_path)
        party_map, parties = _import_parties(session, legacy_path)
        sale_map, bills, updated_bills = _import_bills(
            session, legacy_path, product_map, party_map
        )
        purchase_map, purchases = _import_purchases(
            session, legacy_path, product_map, party_map
        )
        payments = _import_payments(
            session, legacy_path, sale_map, purchase_map
        )
        settings = _import_settings(session, legacy_path, new_path)

        version = (
            session.query(models.Setting)
            .filter(models.Setting.key == "legacy_import_version")
            .first()
        )
        if version:
            version.value = IMPORT_VERSION
        else:
            session.add(
                models.Setting(
                    key="legacy_import_version", value=IMPORT_VERSION
                )
            )

        session.commit()
        return {
            "migrated": True,
            "products": products,
            "parties": parties,
            "bills": bills,
            "updated_bills": updated_bills,
            "purchases": purchases,
            "payments": payments,
            "settings": settings,
        }
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
        engine.dispose()
