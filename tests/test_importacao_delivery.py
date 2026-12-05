import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from io import BytesIO
from zipfile import ZipFile

from PIL import Image, UnidentifiedImageError

from temakeria.db import connect, initialize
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
