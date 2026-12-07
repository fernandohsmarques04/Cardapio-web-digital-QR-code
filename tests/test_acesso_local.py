import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

from werkzeug.security import generate_password_hash

from temakeria import create_app
from temakeria.db import connect, initialize
from temakeria.local_access import ensure_local_administrator, panel_access_url


class AcessoLocalTests(unittest.TestCase):
    def test_acesso_local_e_unico_e_mantem_csrf(self):
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "catalogo.sqlite3"
            initialize(database)
            ensure_local_administrator(database)
            with closing(connect(database, readonly=True)) as db:
                secret = db.execute("SELECT session_key FROM administrator").fetchone()[0]
            browser = create_app(database, admin_key=secret, local_access=True).test_client()
            public = create_app(database).test_client()
            url = urlsplit(panel_access_url(database, 8081))
            self.assertEqual(browser.get("/admin").status_code, 302)
            self.assertNotIn('name="password"', browser.get("/admin/entrar").get_data(as_text=True))
            self.assertEqual(public.get(url.path).status_code, 404)
            self.assertEqual(browser.post(url.path, data={"ticket": url.fragment}).status_code, 400)
            browser.get(url.path)
            with browser.session_transaction() as session:
                csrf = session["csrf"]
            data = {"csrf": csrf, "ticket": url.fragment}
            response = browser.post(url.path, data=data)
            self.assertEqual(response.status_code, 303)
            self.assertEqual(response.location, "/admin/pedidos")
            self.assertEqual(browser.get("/admin").status_code, 200)
            self.assertEqual(browser.get(url.path, headers={"Host": "example.org"}).status_code, 400)
            self.assertEqual(browser.post(url.path, data=data).status_code, 400)
            browser.get(url.path)
            with browser.session_transaction() as session:
                data["csrf"] = session["csrf"]
            self.assertEqual(browser.post(url.path, data=data).status_code, 401)

    def test_preserva_credencial_existente_e_recusa_acesso_vencido(self):
        with tempfile.TemporaryDirectory() as temporary:
            database = Path(temporary) / "catalogo.sqlite3"
            initialize(database)
            password_hash = generate_password_hash("senha de teste")
            with closing(connect(database)) as db, db:
                db.execute("INSERT INTO administrator VALUES (1, ?, 'sessao-teste')", (password_hash,))
            ensure_local_administrator(database)
            url = urlsplit(panel_access_url(database, 8081))
            with closing(connect(database)) as db, db:
                self.assertEqual(tuple(db.execute("SELECT password_hash, session_key FROM administrator").fetchone()),
                                 (password_hash, "sessao-teste"))
                db.execute("UPDATE local_admin_tickets SET expires_at = 0")
            browser = create_app(database, admin_key="sessao-teste", local_access=True).test_client()
            browser.get(url.path)
            with browser.session_transaction() as session:
                csrf = session["csrf"]
            self.assertEqual(browser.post(url.path, data={"ticket": url.fragment, "csrf": csrf}).status_code, 401)
            self.assertEqual(create_app(database, admin_key="sessao-teste").test_client().get(url.path).status_code, 404)
