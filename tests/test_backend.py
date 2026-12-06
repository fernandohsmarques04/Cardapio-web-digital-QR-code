"""Validação de inicialização, backup, QR configurável e credenciais do painel."""
import argparse
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from temakeria import create_app
from temakeria.__main__ import admin_credentials, configure_password, menu_address
from temakeria.db import SCHEMA, backup_database, connect, get_db, initialize


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.path = self.root / "dados com espaço" / "catalogo.sqlite3"
        self.path.parent.mkdir()
        self.backups = self.root / "backups"

    def test_restart_keeps_catalog_edits(self):
        initialize(self.path)
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE products SET price_cents = 4990 WHERE available = 1")
        initialize(self.path)
        with closing(connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM products").fetchone()[0], 8)
            price = db.execute("SELECT price_cents FROM products WHERE available = 1").fetchone()[0]
            self.assertEqual(price, 4990)

    def test_failed_seed_is_safe_to_retry(self):
        with patch("temakeria.db.seed_catalog", side_effect=sqlite3.DatabaseError("teste")):
            with self.assertRaises(sqlite3.DatabaseError):
                initialize(self.path)
        with closing(connect(self.path)) as db:
            self.assertIsNone(db.execute("SELECT 1 FROM sqlite_master").fetchone())
        initialize(self.path)
        with closing(connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM products").fetchone()[0], 8)

    def test_resumes_interrupted_legacy_initialization(self):
        with closing(connect(self.path)) as db:
            db.executescript(";\n".join(SCHEMA))
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)

        initialize(self.path)
        initialize(self.path)

        with closing(connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM products").fetchone()[0], 8)

    def test_unversioned_catalog_with_data_stays_untouched(self):
        with closing(connect(self.path)) as db, db:
            db.executescript(";\n".join(SCHEMA))
            db.execute("INSERT INTO categories (name, visible) VALUES ('Existente', 1)")
        original = self.path.read_bytes()

        with self.assertRaises(sqlite3.DatabaseError):
            initialize(self.path)

        self.assertEqual(self.path.read_bytes(), original)

    def test_unrecognized_database_stays_untouched(self):
        for version in (0, 1, 2):
            with self.subTest(version=version):
                path = self.root / f"outro-{version}.sqlite3"
                with closing(sqlite3.connect(path)) as db, db:
                    db.execute("CREATE TABLE existente (id INTEGER)")
                    db.execute(f"PRAGMA user_version = {version}")
                original = path.read_bytes()
                with self.assertRaises(sqlite3.DatabaseError):
                    initialize(path)
                with self.assertRaises(sqlite3.DatabaseError):
                    backup_database(path, self.backups)
                self.assertEqual(path.read_bytes(), original)
                self.assertFalse(self.backups.exists())

    def test_catalog_request_uses_readonly_database(self):
        initialize(self.path)
        with create_app(self.path).app_context():
            self.assertGreater(get_db().execute("SELECT COUNT(*) FROM categories").fetchone()[0], 0)
            with self.assertRaisesRegex(sqlite3.OperationalError, "readonly"):
                get_db().execute("UPDATE categories SET visible=0")

    def test_backup_restores_committed_changes_photo_and_password(self):
        initialize(self.path)
        picture = (Path(__file__).resolve().parents[1] / "assets" / "poke-salmao.webp").read_bytes()
        parser = argparse.ArgumentParser()
        with patch("getpass.getpass", return_value="senha-temporaria-teste"):
            configure_password(self.path, parser, replace=True)
        with closing(connect(self.path)) as active:
            with active:
                active.execute("UPDATE products SET asset=NULL, photo=?, price_cents=3490 WHERE available=1", (picture,))
            snapshot = backup_database(self.path, self.backups)
            with active:
                active.execute("UPDATE products SET photo=NULL WHERE available=1")
            self.assertNotEqual(snapshot, backup_database(self.path, self.backups))
        restored = self.root / "restaurado.sqlite3"
        shutil.copyfile(snapshot, restored)
        initialize(restored)
        self.assertEqual(admin_credentials(restored)[0], admin_credentials(self.path)[0])
        with closing(connect(restored)) as db:
            row = db.execute("SELECT photo, price_cents FROM products WHERE available=1").fetchone()
            self.assertEqual(tuple(row), (picture, 3490))
        app = create_app(restored, admin_key=admin_credentials(restored)[0]).test_client()
        app.get("/admin/entrar")
        with app.session_transaction() as session:
            csrf = session["csrf"]
        self.assertEqual(app.post("/admin/entrar", data={"csrf": csrf, "password": "senha-temporaria-teste"}).status_code, 303)
        self.assertEqual(app.get("/admin").status_code, 200)

    def test_invalid_reference_leaves_no_partial_backup(self):
        initialize(self.path)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("UPDATE products SET category_id=500")
        with self.assertRaises(sqlite3.DatabaseError):
            backup_database(self.path, self.backups)
        self.assertEqual(list(self.backups.iterdir()), [])

    def test_password_change_invalidates_session_on_restart(self):
        initialize(self.path)
        parser = argparse.ArgumentParser()
        with patch("getpass.getpass", return_value="senha-temporaria-antes"):
            configure_password(self.path, parser, replace=False)
        original = create_app(self.path, admin_key=admin_credentials(self.path)[0]).test_client()
        original.get("/admin/entrar")
        with original.session_transaction() as session:
            csrf = session["csrf"]
        self.assertEqual(original.post("/admin/entrar", data={"csrf": csrf, "password": "senha-temporaria-antes"}).status_code, 303)
        cookie = original.get_cookie("temakeria_admin")
        with patch("getpass.getpass", return_value="senha-temporaria-depois"):
            configure_password(self.path, parser, replace=True)
        restarted = create_app(self.path, admin_key=admin_credentials(self.path)[0]).test_client()
        restarted.set_cookie("temakeria_admin", cookie.value)
        self.assertEqual(restarted.get("/admin").status_code, 302)


class AddressTests(unittest.TestCase):
    def test_menu_url_normalization(self):
        for input_url, expected in (
            ("http://192.168.1.50:8080", "http://192.168.1.50:8080/cardapio"),
            ("https://menu.example.org/cardapio/", "https://menu.example.org/cardapio"),
            ("http://[fd00::42]:8080/", "http://[fd00::42]:8080/cardapio"),
        ):
            with self.subTest(url=input_url):
                self.assertEqual(menu_address(input_url), expected)

    def test_invalid_qr_destinations(self):
        for url in (
            "http://127.0.0.2:8080", "http://localhost.", "http://[0:0:0:0:0:0:0:1]",
            "https://menu.example.org:0", "http://menu.example.org/admin",
        ):
            with self.subTest(url=url), self.assertRaises(argparse.ArgumentTypeError):
                menu_address(url)
