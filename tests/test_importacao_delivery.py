import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile

from PIL import Image, UnidentifiedImageError

from temakeria import create_app
from temakeria.db import backup_database, connect, delivery_options, initialize
from temakeria.importar_delivery import carregar_catalogo


def foto_webp():
    output = BytesIO()
    Image.new("RGB", (2, 2), "white").save(output, "WEBP")
    return output.getvalue()


class ImportacaoDeliveryTests(unittest.TestCase):
    def test_importacao_preserva_catalogo_e_pode_ser_repetida(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "catalogo.sqlite3"
            initialize(database)
            fotos = root / "fotos.zip"
            foto = foto_webp()
            with ZipFile(fotos, "w") as archive:
                archive.writestr("001.webp", foto)
            registros = [
                {"id_origem": "Local1", "categoria": "Combinados", "nome": "Surpresa do Cheff",
                 "descricao": "Preservar", "preco_centavos": 1, "fotos": []},
                {"id_origem": "Item2", "categoria": "Almoço", "nome": "Prato de teste",
                 "descricao": "Descrição nova", "preco_centavos": 2500, "fotos": ["001.webp"]},
            ]
            self.assertEqual(carregar_catalogo(database, registros, fotos), 1)
            self.assertEqual(carregar_catalogo(database, registros, fotos), 0)
            with closing(connect(database)) as db, db:
                db.execute("UPDATE categories SET name = 'Especiais do dia' WHERE name = 'Almoço'")
                db.execute("UPDATE products SET name = 'Prato revisado' WHERE name = 'Prato de teste'")
            self.assertEqual(carregar_catalogo(database, registros, fotos), 0)
            with closing(connect(database)) as db:
                novo = db.execute(
                    "SELECT price_cents, available, photo FROM products WHERE name = ?",
                    ("Prato revisado",),
                ).fetchone()
                self.assertEqual(tuple(novo), (2500, 0, foto))
                self.assertEqual(db.execute(
                    "SELECT price_cents FROM products WHERE name = 'Surpresa do Cheff'"
                ).fetchone()[0], 15000)


    def test_preco_invalido_ou_foto_invalida_nao_altera_banco(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "catalogo.sqlite3"
            initialize(database)
            fotos = root / "fotos.zip"
            with ZipFile(fotos, "w") as archive:
                archive.writestr("001.webp", b"arquivo de texto")
            produto = {
                "id_origem": "Item1", "categoria": "Almoço", "nome": "Prato novo",
                "descricao": "", "preco_centavos": "pendente", "fotos": ["001.webp"],
            }
            with self.assertRaisesRegex(ValueError, "preço inválido"):
                carregar_catalogo(database, [produto], fotos)
            produto["preco_centavos"] = 2500
            with self.assertRaises(UnidentifiedImageError):
                carregar_catalogo(database, [produto], fotos)
            with closing(connect(database)) as db:
                self.assertIsNone(db.execute(
                    "SELECT id FROM categories WHERE name = 'Almoço'"
                ).fetchone())
                self.assertIsNone(db.execute(
                    "SELECT name FROM sqlite_master WHERE name = 'delivery_imports'"
                ).fetchone())


    def test_recupera_todas_as_opcoes_em_banco_ja_importado(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "catalogo.sqlite3"
            initialize(database)
            fotos = root / "fotos.zip"
            with ZipFile(fotos, "w"):
                pass
            produtos = [
                {"id_origem": "Item1", "categoria": "Almoço", "nome": "Prato de teste",
                 "descricao": "", "preco_centavos": None, "fotos": [], "opcoes": [
                     {"grupo": "Porção", "nome": "Pequena", "preco_centavos": 1450},
                     {"grupo": "Porção", "nome": "Grande", "preco_centavos": 2650},
                 ]},
                {"id_origem": "Item2", "categoria": "Almoço", "nome": "Prato com base",
                 "descricao": "", "preco_centavos": 3200, "fotos": [], "opcoes": [
                     {"grupo": "Acompanhamento", "nome": "Arroz", "preco_centavos": None},
                     {"grupo": "Acompanhamento", "nome": "Legumes", "preco_centavos": 500},
                 ]},
                {"id_origem": "Item3", "categoria": "Almoço", "nome": "Prato simples",
                 "descricao": "", "preco_centavos": 2000, "fotos": [], "opcoes": []},
            ]
            self.assertEqual(carregar_catalogo(database, [dict(p, opcoes=[]) for p in produtos], fotos), 3)
            with closing(connect(database)) as db, db:
                db.execute("DROP TABLE delivery_options")
                db.execute(
                    "UPDATE products SET name = 'Nome local', price_cents = 7000, available = 1 "
                    "WHERE id = (SELECT product_id FROM delivery_imports WHERE source_id = ?)",
                    ("Item1",),
                )
                anterior = [tuple(row) for row in db.execute("SELECT * FROM products ORDER BY id")]
            for _ in range(2):
                self.assertEqual(carregar_catalogo(database, produtos, fotos), 0)
            backup = backup_database(database, root / "backups")
            with closing(connect(backup, readonly=True)) as db:
                self.assertEqual([tuple(row) for row in db.execute("SELECT * FROM products ORDER BY id")], anterior)
                self.assertEqual(db.execute("SELECT count(*) FROM delivery_options").fetchone()[0], 2)
                for produto in produtos:
                    product_id = db.execute(
                        "SELECT product_id FROM delivery_imports WHERE source_id = ?", (produto["id_origem"],)
                    ).fetchone()[0]
                    opcoes = delivery_options(db, product_id=product_id).get(product_id)
                    if produto["opcoes"]:
                        self.assertEqual(opcoes["items"], produto["opcoes"])
                        self.assertEqual(opcoes["replaces_base"], produto["preco_centavos"] is None)
                        self.assertFalse(opcoes["approved"])
                    else:
                        self.assertIsNone(opcoes)

    def test_opcoes_dependem_de_aprovacao_e_disponibilidade(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "catalogo.sqlite3"
            initialize(database)
            fotos = root / "fotos.zip"
            with ZipFile(fotos, "w"):
                pass
            produto = {
                "id_origem": "Item1", "categoria": "Almoço", "nome": "Prato de teste",
                "descricao": "", "preco_centavos": None, "fotos": [],
                "opcoes": [
                    {"grupo": "Tamanho", "nome": "Meia porção", "preco_centavos": 2250},
                    {"grupo": "Tamanho", "nome": "Porção inteira", "preco_centavos": 3900},
                ],
            }
            self.assertEqual(carregar_catalogo(database, [produto], fotos), 1)
            with closing(connect(database)) as db:
                product_id, category_id = db.execute(
                    "SELECT id, category_id FROM products WHERE name = ?", (produto["nome"],)
                ).fetchone()
            editor = f"/admin/produtos/{product_id}"
            admin = create_app(database, admin_key="teste").test_client()
            public = create_app(database).test_client()
            with admin.session_transaction() as session:
                session.update(authenticated=True, csrf="teste")
            form = {"csrf": "teste", "name": produto["nome"], "category_id": category_id}
            self.assertIn("Meia porção", admin.get(editor).get_data(as_text=True))
            self.assertEqual(admin.post(editor, data=dict(form, available="on")).status_code, 400)
            self.assertEqual(admin.post(editor, data=dict(form, price="25,00", available="on")).status_code, 303)
            self.assertNotIn("Meia porção", public.get("/cardapio").get_data(as_text=True))
            self.assertEqual(admin.post(editor, data=dict(form, approve_options="on", available="on")).status_code, 303)
            self.assertEqual(carregar_catalogo(database, [produto], fotos), 0)
            html = public.get("/cardapio").get_data(as_text=True)
            self.assertIn("A partir de", html)
            self.assertIn("Meia porção · R$ 22,50", html)
            self.assertIn("Porção inteira · R$ 39,00", html)
            self.assertEqual(admin.post(f"{editor}/disponibilidade", data={"csrf": "teste", "available": "0"}).status_code, 303)
            self.assertNotIn("Meia porção", public.get("/cardapio").get_data(as_text=True))
            self.assertEqual(admin.post(editor, data=dict(form, price="25,00", available="on")).status_code, 303)
            self.assertNotIn("Meia porção", public.get("/cardapio").get_data(as_text=True))
