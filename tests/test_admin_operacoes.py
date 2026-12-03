"""Operações do painel em uma cópia temporária do catálogo."""
import io
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from PIL import Image

from temakeria import create_app
from temakeria.db import connect, initialize


class AdminOperacoesTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.db = Path(temporary.name) / "teste.sqlite3"
        initialize(self.db)
        self.admin = create_app(self.db, admin_key="sessao-de-teste").test_client()
        self.public = create_app(self.db).test_client()
        with self.admin.session_transaction() as session:
            session.update(authenticated=True, csrf="formulario-de-teste")

    def post(self, path, **fields):
        return self.admin.post(path, data={"csrf": "formulario-de-teste", **fields})

    def value(self, query, *parameters):
        with closing(connect(self.db)) as db:
            return db.execute(query, parameters).fetchone()[0]

    def test_categoria_produto_e_foto(self):
        self.assertEqual(self.post("/admin/categorias/nova", name="Entradas", visible="on").status_code, 303)
        category = self.value("SELECT id FROM categories WHERE name = ?", "Entradas")
        duplicate = self.post("/admin/categorias/nova", name="Entradas")
        self.assertEqual(duplicate.status_code, 400)
        picture = io.BytesIO()
        Image.new("RGB", (8, 8), "white").save(picture, format="PNG")
        picture.seek(0)
        fields = dict(category_id=str(category), name="Shimeji", price="29,90", available="on")
        created = self.post("/admin/produtos/novo", **fields, photo=(picture, "prato.png"))
        self.assertEqual(created.status_code, 303)
        product = self.value("SELECT id FROM products WHERE name = ?", "Shimeji")
        self.assertEqual(self.value("SELECT price_cents FROM products WHERE id = ?", product), 2990)
        photo_path = f"/cardapio/fotos/{product}"
        photo = self.public.get(photo_path)
        self.assertEqual(photo.mimetype, "image/webp")
        with Image.open(io.BytesIO(photo.data)) as converted:
            self.assertEqual(converted.format, "WEBP")
        self.assertIn("Shimeji", self.public.get("/cardapio").get_data(as_text=True))
        self.assertEqual(self.post(f"/admin/categorias/{category}", name="Entradas frias").status_code, 303)
        self.assertEqual(self.public.get(photo_path).status_code, 404)
        self.assertEqual(self.admin.get(f"/admin/produtos/{product}/foto").status_code, 200)
        self.assertIn("Shimeji", self.admin.get("/admin?estado=oculto").get_data(as_text=True))
        fields.update(price="35,50", name="Shimeji especial")
        self.assertEqual(self.post(f"/admin/produtos/{product}", **fields, remove_photo="on").status_code, 303)
        self.assertEqual(self.admin.get(f"/admin/produtos/{product}/foto").status_code, 404)
        editor = self.admin.get(f"/admin/produtos/{product}").get_data(as_text=True)
        self.assertIn("35,50", editor)
        self.assertIn("Shimeji especial", editor)

    def test_filtros_combinados_e_busca_sem_acentos(self):
        category = self.value("SELECT id FROM categories WHERE name = ?", "Pokes")
        params = dict(categoria=category, q="CAMARAO", estado="indisponivel")
        html = self.admin.get("/admin", query_string=params).get_data(as_text=True)
        self.assertIn("Poke de camarão", html)
        self.assertNotIn("Poke de salmão", html)
        params["estado"] = "publicado"
        html = self.admin.get("/admin", query_string=params).get_data(as_text=True)
        self.assertIn("Nenhum produto corresponde", html)

    def test_disponibilidade_idempotente_e_retorno_filtrado(self):
        product = self.value("SELECT id FROM products WHERE available = 1")
        path = f"/admin/produtos/{product}/disponibilidade?q=surpresa&estado=publicado"
        for _ in range(2):
            paused = self.post(path, available="0")
            self.assertEqual(paused.status_code, 303)
            self.assertIn("estado=publicado", paused.location)
            self.assertIn("q=surpresa", paused.location)
            self.assertNotIn("Surpresa do Cheff", self.public.get("/cardapio").get_data(as_text=True))
        self.assertEqual(self.post(path, available="1").status_code, 303)
        self.assertIn("Surpresa do Cheff", self.public.get("/cardapio").get_data(as_text=True))
        self.assertEqual(self.post(path, available="2").status_code, 400)
        self.assertEqual(self.post("/admin/produtos/999/disponibilidade", available="1").status_code, 404)

    def test_disponibilizar_exige_preco(self):
        product = self.value("SELECT id FROM products WHERE price_cents IS NULL LIMIT 1")
        response = self.post(f"/admin/produtos/{product}/disponibilidade", available="1")
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.location, f"/admin/produtos/{product}")
        self.assertIn("Informe um preço", self.admin.get(response.location).get_data(as_text=True))
        self.assertEqual(self.value("SELECT available FROM products WHERE id = ?", product), 0)

    def test_controle_rapido_exige_sessao_e_csrf(self):
        product = self.value("SELECT id FROM products WHERE available = 1")
        path = f"/admin/produtos/{product}/disponibilidade"
        self.assertEqual(self.admin.post(path, data={"available": "0"}).status_code, 400)
        self.assertEqual(self.public.post(path).status_code, 404)
        self.assertEqual(self.post("/admin/sair").status_code, 303)
        self.admin.get("/admin/entrar")
        with self.admin.session_transaction() as session:
            token = session["csrf"]
        self.assertEqual(self.admin.post(path, data={"csrf": token, "available": "0"}).status_code, 302)
        self.assertEqual(self.value("SELECT available FROM products WHERE id = ?", product), 1)
