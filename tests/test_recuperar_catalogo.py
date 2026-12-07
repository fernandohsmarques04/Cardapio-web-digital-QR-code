import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from temakeria.db import connect, initialize
from temakeria.recuperar_catalogo import recover_catalog


class RecuperarCatalogoTests(unittest.TestCase):
    def test_recupera_catalogo_anterior_com_configuracao_sem_sobrescrever(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old = root / "anterior"
            source = old / "data" / "temakeria.sqlite3"
            initialize(source)
            with closing(connect(source)) as db, db:
                db.execute("UPDATE products SET price_cents = 2000 WHERE available = 1")
                db.execute("INSERT INTO administrator VALUES (1, 'hash-ficticio', 'sessao-ficticia')")
                db.execute("UPDATE dining_tables SET token = 'teste' WHERE id = 1")
                db.executemany(
                    """INSERT INTO table_orders (table_id, request_key, items_json, notes, total_cents, print_state)
                       VALUES (1, ?, '[]', '', 2000, ?)""",
                    [(state, state) for state in ("pending", "sending", "sent")],
                )
            (old / "endereco-cardapio.txt").write_text("http://192.0.2.12:8080/cardapio", encoding="utf-8")
            (old / "impressora-comandas.txt").write_text("Térmica de teste", encoding="utf-8")
            target = root / "nova"
            destination = target / "data" / "temakeria.sqlite3"
            original = source.read_bytes()
            self.assertFalse(recover_catalog(source, destination, target, confirm=lambda _: "N"))
            self.assertFalse(destination.exists())
            self.assertTrue(recover_catalog(source, destination, target, confirm=lambda _: "S"))
            self.assertEqual(source.read_bytes(), original)
            with closing(connect(destination, readonly=True)) as db:
                self.assertEqual(db.execute("SELECT price_cents FROM products WHERE available = 1").fetchone()[0], 2000)
                self.assertEqual(db.execute("SELECT password_hash FROM administrator").fetchone()[0], "hash-ficticio")
                states = [row[0] for row in db.execute("SELECT print_state FROM table_orders ORDER BY id")]
                self.assertEqual(states, ["review", "review", "sent"])
            self.assertEqual((target / "impressora-comandas.txt").read_text(encoding="utf-8"), "Térmica de teste")
            self.assertEqual((target / "endereco-cardapio.txt").read_text(encoding="utf-8"), "http://192.0.2.12:8080/cardapio")
            recovered = destination.read_bytes()
            with self.assertRaises(FileExistsError):
                recover_catalog(source, destination, target, confirm=lambda _: "S")
            self.assertEqual(destination.read_bytes(), recovered)
