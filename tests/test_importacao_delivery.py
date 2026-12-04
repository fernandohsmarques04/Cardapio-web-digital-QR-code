import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile

from temakeria.db import connect, initialize
from temakeria.importar_delivery import carregar_catalogo


class ImportacaoDeliveryTests(unittest.TestCase):
    def test_importacao_preserva_catalogo_e_pode_ser_repetida(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "catalogo.sqlite3"
            initialize(database)
            fotos = root / "fotos.zip"
            with ZipFile(fotos, "w") as archive:
                archive.writestr("001.webp", b"foto de teste")
            registros = [
                {"categoria": "Combinados", "nome": "Surpresa do Cheff",
                 "descricao": "Preservar", "preco_centavos": 1, "fotos": []},
                {"categoria": "Almoço", "nome": "Prato de teste",
                 "descricao": "Descrição nova", "preco_centavos": 2500, "fotos": ["001.webp"]},
            ]
            self.assertEqual(carregar_catalogo(database, registros, fotos), 1)
            self.assertEqual(carregar_catalogo(database, registros, fotos), 0)
            with closing(connect(database)) as db:
                novo = db.execute(
                    "SELECT price_cents, available, photo FROM products WHERE name = ?",
                    ("Prato de teste",),
                ).fetchone()
                self.assertEqual(tuple(novo), (2500, 0, b"foto de teste"))
                self.assertEqual(db.execute(
                    "SELECT price_cents FROM products WHERE name = 'Surpresa do Cheff'"
                ).fetchone()[0], 15000)
