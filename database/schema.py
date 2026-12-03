"""Small, idempotent schema upgrades for existing databases.

``Base.metadata.create_all`` creates missing tables but never adds new columns
to a table that already exists. These ALTER statements keep older databases
usable after new fields are added to the models.
"""

from sqlalchemy import inspect


_BILL_COLUMNS = {
    "party_id": "INTEGER",
    "tax": "FLOAT DEFAULT 0",
    "discount": "FLOAT DEFAULT 0",
    "paid": "FLOAT DEFAULT 0",
    "payment_mode": "VARCHAR(20) DEFAULT 'Cash'",
    "notes": "VARCHAR(500) DEFAULT ''",
}

_PRODUCT_COLUMNS = {
    "reorder_level": "INTEGER DEFAULT 5",
}

_COLUMN_UPGRADES = {
    "bills": _BILL_COLUMNS,
    "products": _PRODUCT_COLUMNS,
}


def ensure_schema(engine):
    """Add columns that older SQLite databases are missing."""
    if engine.dialect.name != "sqlite":
        return

    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    for table, columns in _COLUMN_UPGRADES.items():
        if table not in tables:
            continue
        existing = {column["name"] for column in inspector.get_columns(table)}
        missing = {
            name: definition
            for name, definition in columns.items()
            if name not in existing
        }
        if not missing:
            continue
        with engine.begin() as connection:
            for name, definition in missing.items():
                connection.exec_driver_sql(
                    f"ALTER TABLE {table} ADD COLUMN {name} {definition}"
                )
