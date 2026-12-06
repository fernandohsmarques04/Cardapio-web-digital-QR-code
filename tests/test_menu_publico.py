"""Contrato HTML do cardápio, inclusive com JavaScript desativado."""
import tempfile
import unittest
from contextlib import closing
from html.parser import HTMLParser
from pathlib import Path

from temakeria import create_app
from temakeria.db import connect, initialize


class Elementos(HTMLParser):
    def __init__(self, markup):
        super().__init__()
        self.inicios = []
        self.feed(markup)

    def handle_starttag(self, tag, attrs):
        self.inicios.append((tag, dict(attrs)))

    def atributos(self, tag):
        return [attrs for name, attrs in self.inicios if name == tag]


class MenuPublicoTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "cardapio.sqlite3"
        initialize(self.path)
        self.client = create_app(self.path).test_client()

    def test_categorias_apontam_para_secoes_com_pratos_publicados(self):
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE products SET available = 1, price_cents = 7990 WHERE name = 'Poke de salmão'")

        markup = self.client.get("/cardapio").get_data(as_text=True)
        elements = Elementos(markup)
        targets = {a["href"][1:] for a in elements.atributos("a") if a.get("data-category")}
        sections = {sec["id"] for sec in elements.atributos("section")}
        self.assertEqual(len(targets), 2)
        self.assertEqual(targets, sections)
        self.assertIn("Poke de salmão", markup)
        self.assertIn("R$ 79,90", markup)
        self.assertNotIn("Poke de camarão", markup)
        self.assertIn("Buscar no cardápio", markup)

    def test_catalogo_vazio(self):
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE products SET available = 0")
        markup = self.client.get("/cardapio").get_data(as_text=True)
        self.assertIn("Nenhum produto disponível", markup)
        self.assertFalse(Elementos(markup).atributos("article"))
        self.assertNotIn('id="busca"', markup)


if __name__ == "__main__":
    unittest.main()
