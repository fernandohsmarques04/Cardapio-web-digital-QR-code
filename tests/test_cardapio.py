"""Testes de regressão do cardápio independente, sem dados reais."""
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from werkzeug.security import generate_password_hash

from temakeria import create_app
from temakeria.db import backup_database, connect, initialize


class CardapioTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "catalogo.sqlite3"
        initialize(self.db)
        with closing(connect(self.db)) as db, db:
            db.execute(
                "INSERT INTO administrator (id, password_hash, session_key) VALUES (1, ?, ?)",
                (generate_password_hash("senha-de-teste-123"), "chave-apenas-para-teste"),
            )
        self.public = create_app(self.db).test_client()
        self.admin = create_app(
            self.db, admin_key="chave-apenas-para-teste",
            menu_url="https://example.com/cardapio",
        ).test_client()

    def login(self):
        self.admin.get("/admin/entrar")
        with self.admin.session_transaction() as session:
            token = session["csrf"]
        return self.admin.post("/admin/entrar", data={
            "csrf": token, "password": "senha-de-teste-123"
        })

    def test_menu_publico(self):
        response = self.public.get("/cardapio")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Surpresa do Cheff", response.get_data(as_text=True))
        self.assertNotIn("Poke de camarão", response.get_data(as_text=True))
        self.assertEqual(self.public.get("/").status_code, 302)

    def test_isolamento(self):
        self.assertEqual(self.public.get("/admin").status_code, 404)
        self.assertEqual(self.public.get("/institucional").status_code, 404)
        self.assertEqual(self.admin.get("/admin").status_code, 302)
        self.assertEqual(self.admin.get("/cardapio").status_code, 404)

    def test_login_e_qr(self):
        self.assertEqual(self.login().status_code, 303)
        self.assertEqual(self.admin.get("/admin").status_code, 200)
        response = self.admin.get("/admin/qr.png")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "image/png")
        self.assertTrue(response.data.startswith(b"\x89PNG\r\n\x1a\n"))

    def test_csrf(self):
        self.assertEqual(self.admin.post("/admin/entrar", data={
            "password": "senha-de-teste-123"
        }).status_code, 400)

    def test_foto_do_catalogo(self):
        with closing(connect(self.db)) as db:
            product_id = db.execute(
                "SELECT id FROM products WHERE available = 1"
            ).fetchone()[0]
        response = self.public.get(f"/cardapio/fotos/{product_id}")
        self.addCleanup(response.close)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "image/webp")

    def test_categoria_oculta(self):
        with closing(connect(self.db)) as db, db:
            db.execute("UPDATE categories SET visible = 0")
        self.assertNotIn("Surpresa do Cheff", self.public.get(
            "/cardapio").get_data(as_text=True))

    def test_backup(self):
        snapshot = backup_database(self.db, Path(self.temp.name) / "backups")
        with closing(connect(snapshot)) as db:
            self.assertEqual(db.execute("PRAGMA quick_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM products").fetchone()[0], 8)


if __name__ == "__main__":
    unittest.main()
