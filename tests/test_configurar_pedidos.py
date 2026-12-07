from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from temakeria.configurar_pedidos import configure, prepare_demo
from temakeria.db import connect, initialize


class ConfiguracaoPedidosTests(unittest.TestCase):
    def test_configura_ip_e_impressora_sem_substituir_escolhas_ao_pular(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            address = root / "endereco-cardapio.txt"
            printer = root / "impressora-comandas.txt"
            with patch("builtins.input", side_effect=["", "1"]), patch("builtins.print"):
                configure(root, ["192.0.2.10"], ["Térmica de teste"])
            self.assertEqual(address.read_text(encoding="utf-8"), "http://192.0.2.10:8080/cardapio\n")
            self.assertEqual(printer.read_text(encoding="utf-8"), "Térmica de teste\n")
            with patch("builtins.input", side_effect=["0", "0"]), patch("builtins.print"):
                configure(root, ["192.0.2.20"], ["Outra fila"])
            self.assertEqual(address.read_text(encoding="utf-8"), "http://192.0.2.10:8080/cardapio\n")
            self.assertEqual(printer.read_text(encoding="utf-8"), "Térmica de teste\n")

    def test_configura_rede_sem_impressora(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            with patch("builtins.input", side_effect=["2"]), patch("builtins.print"):
                configure(root, ["192.0.2.10", "192.0.2.20"], [])
            self.assertEqual((root / "endereco-cardapio.txt").read_text(encoding="utf-8"),
                             "http://192.0.2.20:8080/cardapio\n")
            self.assertFalse((root / "impressora-comandas.txt").exists())

    def test_cria_mesa_e_produto_de_teste_uma_vez_em_banco_separado(self):
        with TemporaryDirectory() as directory:
            real = Path(directory) / "temakeria.sqlite3"
            demo = real.with_name("teste-pedidos.sqlite3")
            initialize(real)
            initialize(demo)
            original = real.read_bytes()
            prepare_demo(demo)
            with closing(connect(demo, readonly=True)) as db:
                table = db.execute("SELECT number, token FROM dining_tables WHERE number = 1").fetchone()
                product = db.execute(
                    "SELECT name, price_cents FROM products JOIN order_products ON product_id = id"
                ).fetchone()
            prepare_demo(demo)
            with closing(connect(demo, readonly=True)) as db:
                self.assertEqual(db.execute("SELECT token FROM dining_tables WHERE number = 1").fetchone()[0], table["token"])
                self.assertEqual(db.execute("SELECT count(*) FROM order_products").fetchone()[0], 1)
            self.assertEqual(table["number"], 1)
            self.assertEqual(tuple(product), ("Temaki de demonstração", 1250))
            self.assertEqual(real.read_bytes(), original)
