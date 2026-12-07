"""Autenticação e autorização reais sobre um banco temporário."""

import secrets
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from urllib.parse import urlsplit

from werkzeug.security import check_password_hash

from temakeria import create_app
from temakeria.db import connect, initialize
from temakeria.local_access import ensure_local_administrator, panel_access_url


class SecurityTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.database = Path(directory.name) / "teste.sqlite3"
        initialize(self.database)
        ensure_local_administrator(self.database)
        self.key = secrets.token_hex(32)
        self.password = secrets.token_urlsafe(16)
        self.app = create_app(self.database, admin_key=self.key, local_access=True)
        self.app.testing = True
        self.public = create_app(self.database, order_key=secrets.token_hex(32)).test_client()
        self.manager = self.local_access()

    def local_access(self):
        browser = self.app.test_client()
        url = urlsplit(panel_access_url(self.database, 8081))
        browser.get(url.path)
        self.assertEqual(self.post(browser, url.path, ticket=url.fragment).status_code, 303)
        self.assertEqual(browser.get("/admin/equipe").status_code, 200)
        return browser

    def post(self, browser, path, **data):
        with browser.session_transaction() as cookie:
            data["csrf"] = cookie["csrf"]
        return browser.post(path, data=data)

    def create(self, login, role, **extra):
        form = dict(name="Teste", login=login, role=role, password=self.password, confirm=self.password)
        return self.post(self.manager, "/admin/equipe", **{**form, **extra})

    def login(self, username, status=303):
        browser = self.app.test_client()
        browser.get("/admin/entrar")
        response = self.post(browser, "/admin/entrar", login=username, password=self.password)
        self.assertEqual(response.status_code, status)
        if status == 303:
            self.assertEqual(response.location, "/admin/pedidos")
            self.assertEqual(browser.get(response.location).status_code, 200)
        return browser

    def activate(self):
        self.assertEqual(self.create("chefia", "gerente").status_code, 303)
        self.manager = self.login("chefia")

    def test_primeiro_gerente_bloqueia_atalho_ticket_antigo_e_sessao_anterior(self):
        another = self.local_access()
        pending = urlsplit(panel_access_url(self.database, 8081))
        self.assertEqual(self.create("balcao", "caixa").status_code, 400)
        self.assertEqual(self.create("chefia", "gerente", password="curta", confirm="curta").status_code, 400)
        self.activate()
        self.assertEqual(another.get("/admin").status_code, 302)
        self.assertEqual(panel_access_url(self.database, 8081), "http://127.0.0.1:8081/admin/entrar")
        another.get("/admin/entrar")
        response = self.post(another, pending.path, ticket=pending.fragment)
        self.assertEqual(response.location, "/admin/entrar")
        self.assertEqual(another.get("/admin/equipe").status_code, 302)
        with closing(connect(self.database)) as db:
            hashed = db.execute("SELECT password_hash FROM staff").fetchone()[0]
            self.assertNotIn(self.password, hashed)
            self.assertTrue(check_password_hash(hashed, self.password))
            self.assertNotIn(self.password, str([tuple(row) for row in db.execute("SELECT * FROM admin_audit")]))
            self.assertEqual(db.execute("SELECT count(*) FROM local_admin_tickets").fetchone()[0], 0)
        initialize(self.database)
        self.assertEqual(self.login("desconhecido", 401).get("/admin").status_code, 302)
        self.assertEqual(self.post(self.manager, "/admin/equipe/1", login="chefia", name="Chefe",
                                   role="gerente").status_code, 400)

    def test_funcoes_no_servidor_e_na_interface(self):
        self.activate()
        for role in ("caixa", "atendente"):
            self.assertEqual(self.create(role, role).status_code, 303)
            browser = self.login(role)
            body = browser.get("/admin/pedidos").get_data(as_text=True)
            self.assertNotIn('href="/admin/equipe"', body)
            self.assertEqual(browser.get("/admin/atendimentos").status_code, 200 if role == "caixa" else 403)
            self.assertEqual(browser.get("/admin/impressoes").status_code, 200)
            for path in ("", "/produtos/novo", "/mesas", "/mesas/qr.zip", "/relatorios",
                         "/configuracoes", "/equipe", "/produtos/1/opcoes"):
                self.assertEqual(browser.get("/admin" + path).status_code, 403, path)
            for path in ("/categorias/nova", "/mesas", "/pedidos/liberar-produtos", "/configuracoes",
                         "/equipe/1", "/produtos/1/disponibilidade"):
                self.assertEqual(self.post(browser, "/admin" + path).status_code, 403, path)
        self.assertEqual(self.public.get("/admin/equipe").status_code, 404)

    def test_replay_de_cookie_apos_saida_expiracao_e_desativacao(self):
        self.activate()
        self.create("balcao", "caixa")
        browser = self.login("balcao")
        old = browser.get_cookie("temakeria_admin")
        self.assertTrue(old.http_only)
        self.assertEqual(old.same_site, "Strict")
        self.assertEqual(self.post(browser, "/admin/sair").status_code, 303)
        browser.set_cookie(old.key, old.value)
        self.assertEqual(browser.get("/admin/pedidos").status_code, 302)
        browser = self.login("balcao")
        with closing(connect(self.database)) as db, db:
            db.execute("UPDATE panel_sessions SET expires_at=0 WHERE staff_id=2")
        self.assertEqual(browser.get("/admin/pedidos").status_code, 302)
        browser = self.login("balcao")
        self.assertEqual(self.post(self.manager, "/admin/equipe/2", name="Caixa", login="balcao",
                                   role="caixa").status_code, 303)
        self.assertEqual(browser.get("/admin/pedidos").status_code, 302)
        self.login("balcao", 401)

    def test_loopback_csrf_xss_e_validacao(self):
        for path in ("/admin", "/admin/equipe", "/admin/acesso-local", "/"):
            response = self.manager.get(path, environ_overrides={"REMOTE_ADDR": "192.0.2.3"},
                                        headers={"X-Forwarded-For": "127.0.0.1"})
            self.assertEqual(response.status_code, 403)
        self.assertEqual(self.manager.post("/admin/equipe", data={"csrf": "falso"}).status_code, 400)
        self.assertEqual(self.create("a' or 1=1", "gerente").status_code, 400)
        self.assertEqual(self.create("chefia", "diretor").status_code, 400)
        self.activate()
        self.assertEqual(self.create("salao", "atendente", name="<script>alert(1)</script>").status_code, 303)
        page = self.manager.get("/admin/equipe")
        self.assertIn("&lt;script&gt;", page.get_data(as_text=True))
        self.assertNotIn("<script>alert", page.get_data(as_text=True))
        self.assertIn("frame-ancestors 'none'", page.headers["Content-Security-Policy"])
        self.assertEqual(page.headers["Cache-Control"], "no-store")
        self.assertEqual(self.create("SALAO", "atendente").status_code, 400)

    def test_limites_independentes_e_cabecalhos_forjados(self):
        for i in range(12):
            response = self.manager.post("/admin/entrar", headers={"X-Forwarded-For": f"192.0.2.{i}"})
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "60")
        self.assertEqual(self.manager.get("/admin/equipe").status_code, 200)
        for slug, amount in (("ativar", 15), ("pedidos", 40)):
            path = f"/mesa/{'a' * 32}/{slug}"
            for _ in range(amount):
                self.assertEqual(self.public.post(path).status_code, 400)
            self.assertEqual(self.public.post(path).status_code, 429)
            self.assertEqual(self.public.post(path.replace("a" * 32, "b" * 32)).status_code, 400)
