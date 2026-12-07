import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from flask import current_app, g


SCHEMA_VERSION = 1
SCHEMA = (
    """CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL COLLATE NOCASE UNIQUE,
    visible INTEGER NOT NULL CHECK (visible IN (0, 1))
)""",
    """CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    price_cents INTEGER CHECK (price_cents >= 0),
    price_from INTEGER NOT NULL DEFAULT 0 CHECK (price_from IN (0, 1)),
    available INTEGER NOT NULL CHECK (available IN (0, 1)),
    asset TEXT,
    photo BLOB,
    CHECK (available = 0 OR price_cents IS NOT NULL),
    CHECK (asset IS NULL OR photo IS NULL)
)""",
    "CREATE INDEX IF NOT EXISTS product_category ON products(category_id)",
    """CREATE TABLE IF NOT EXISTS administrator (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    password_hash TEXT NOT NULL,
    session_key TEXT NOT NULL
)""",
)

LOCAL_ACCESS_SCHEMA = """CREATE TABLE IF NOT EXISTS local_admin_tickets (
    digest TEXT PRIMARY KEY,
    expires_at INTEGER NOT NULL
)"""

ORDER_SCHEMA = (
    """CREATE TABLE IF NOT EXISTS delivery_options (
        product_id INTEGER PRIMARY KEY REFERENCES products(id) ON DELETE CASCADE,
        options_json TEXT NOT NULL,
        replaces_base INTEGER NOT NULL CHECK (replaces_base IN (0, 1)),
        approved INTEGER NOT NULL DEFAULT 0 CHECK (approved IN (0, 1))
    )""",
    """CREATE TABLE IF NOT EXISTS dining_tables (
        id INTEGER PRIMARY KEY,
        number INTEGER NOT NULL UNIQUE CHECK (number BETWEEN 1 AND 999),
        token TEXT NOT NULL UNIQUE,
        active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
    )""",
    """CREATE TABLE IF NOT EXISTS order_products (
        product_id INTEGER PRIMARY KEY REFERENCES products(id) ON DELETE CASCADE
    )""",
    """CREATE TABLE IF NOT EXISTS order_option_rules (
        product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
        group_name TEXT NOT NULL,
        minimum INTEGER NOT NULL CHECK (minimum >= 0),
        maximum INTEGER NOT NULL CHECK (maximum >= minimum),
        PRIMARY KEY (product_id, group_name)
    )""",
    """CREATE TABLE IF NOT EXISTS table_orders (
        id INTEGER PRIMARY KEY,
        table_id INTEGER NOT NULL REFERENCES dining_tables(id),
        request_key TEXT NOT NULL,
        items_json TEXT NOT NULL,
        notes TEXT NOT NULL,
        total_cents INTEGER NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        print_state TEXT NOT NULL DEFAULT 'pending'
            CHECK (print_state IN ('pending', 'sending', 'sent', 'review')),
        UNIQUE (table_id, request_key)
    )""",
)

INITIAL_CATALOG = {
    "Combinados": [
        ("Combinado do Chef", "combinado-chef.webp"),
        ("Combinado Tradicional", "combinado-tradicional.webp"),
    ],
    "Pokes": [
        ("Poke de camarão", "poke-camarao.webp"),
        ("Poke de salmão", "poke-salmao.webp"),
    ],
    "Sushis & niguiris": [("Niguiris", "niguiris.webp")],
    "Especiais": [
        ("Peças especiais", "especiais.webp"),
        ("Sushi no copo", "sushi-copo.webp"),
    ],
}


def connect(path, *, readonly=False):
    if readonly:
        uri = f"{Path(path).resolve().as_uri()}?mode=ro"
        db = sqlite3.connect(uri, uri=True, timeout=10)
    else:
        db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def check_catalog_schema(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version != SCHEMA_VERSION:
        raise sqlite3.DatabaseError(f"Versão de catálogo não suportada: {version}.")
    # Check the columns consumed by this version, including on restored databases.
    db.execute("SELECT id, name, visible FROM categories LIMIT 0")
    db.execute("""SELECT id, category_id, name, description, price_cents, price_from,
                         available, asset, photo FROM products LIMIT 0""")
    db.execute("SELECT id, password_hash, session_key FROM administrator LIMIT 0")


def is_empty_legacy_catalog(db, schema):
    # The old initializer committed the DDL before inserting the catalog.
    # SQLite omits IF NOT EXISTS from the SQL stored in sqlite_master.
    expected = {
        " ".join(statement.replace(" IF NOT EXISTS ", " ", 1).split())
        for statement in SCHEMA
    }
    actual = {" ".join(row["sql"].split()) for row in schema if row["sql"] is not None}
    if actual != expected:
        return False
    return not db.execute(
        """SELECT 1 FROM categories
           UNION ALL SELECT 1 FROM products
           UNION ALL SELECT 1 FROM administrator LIMIT 1"""
    ).fetchone()


def initialize(path):
    from .print_history import install_history
    from .service import migrate_service
    from .staff import initialize_staff

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(path)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version:
                check_catalog_schema(db)
            else:
                schema = db.execute("SELECT sql FROM sqlite_master").fetchall()
                if schema and not is_empty_legacy_catalog(db, schema):
                    raise sqlite3.DatabaseError("O arquivo existente não é um catálogo inicializado.")
                for statement in SCHEMA:
                    db.execute(statement)
                seed_catalog(db)
                db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            db.execute(LOCAL_ACCESS_SCHEMA)
            for statement in ORDER_SCHEMA:
                db.execute(statement)
            migrate_service(db)
            install_history(db)
            initialize_staff(db)
        db.execute("PRAGMA journal_mode = WAL")


def seed_catalog(db):
    for category, products in INITIAL_CATALOG.items():
        category_id = db.execute(
            "INSERT INTO categories (name, visible) VALUES (?, 1)", (category,)
        ).lastrowid
        db.executemany(
            "INSERT INTO products (category_id, name, available, asset) VALUES (?, ?, 0, ?)",
            [(category_id, name, asset) for name, asset in products],
        )
        if category == "Combinados":
            db.execute(
                """INSERT INTO products
                   (category_id, name, description, price_cents, price_from, available, asset)
                   VALUES (?, ?, ?, 15000, 1, 1, 'combinado-chef.webp')""",
                (
                    category_id,
                    "Surpresa do Cheff",
                    "Uma seleção surpresa de sushis em 30, 50 ou 100 peças. "
                    "Consulte os valores de cada tamanho.",
                ),
            )


def backup_database(path, directory):
    with closing(connect(path, readonly=True)) as source:
        check_catalog_schema(source)
        directory.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".backup-", dir=directory) as temporary:
            snapshot = Path(temporary) / "temakeria.sqlite3"
            snapshot.touch(mode=0o600)
            with closing(sqlite3.connect(snapshot)) as destination:
                source.backup(destination, pages=128)
                destination.execute("PRAGMA journal_mode = DELETE")
                check_catalog_schema(destination)
                if destination.execute("PRAGMA foreign_key_check").fetchone():
                    raise sqlite3.DatabaseError("A cópia contém referências inválidas entre tabelas.")
                if destination.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                    raise sqlite3.DatabaseError("O SQLite encontrou um problema na cópia.")

            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            output = directory / f"temakeria-{timestamp}-{uuid4().hex[:8]}.sqlite3"
            return snapshot.replace(output)


def delivery_options(db, *, product_id=None, approved_only=True):
    """Read options if this installation has run the updated importer."""
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'delivery_options'"
    ).fetchone():
        return {}
    if product_id is None:
        rows = db.execute("SELECT * FROM delivery_options WHERE approved = 1 OR ? = 0", (approved_only,))
    else:
        rows = db.execute("SELECT * FROM delivery_options WHERE product_id = ?", (product_id,))
    return {
        row["product_id"]: {
            "items": json.loads(row["options_json"]),
            "replaces_base": row["replaces_base"],
            "approved": row["approved"],
        }
        for row in rows
    }


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"], readonly=current_app.config["DATABASE_READONLY"])
    return g.db


def close_db(error):
    db = g.pop("db", None)
    if db is not None:
        db.close()
