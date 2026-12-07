import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

from temakeria import create_app
from temakeria.recuperar_catalogo import recover_catalog
from temakeria.db import backup_database, connect, initialize
from temakeria.importar_delivery import carregar_catalogo
from temakeria.printing import print_receipt, process_pending, receipt_lines, recover_interrupted_prints


class PedidosTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.database = self.root / "catalogo.sqlite3"
        initialize(self.database)
        photos = self.root / "ficticias.zip"
        with ZipFile(photos, "w"):
            pass
        carregar_catalogo(self.database, [{
            "id_origem": "Demo1", "categoria": "Demonstração", "nome": "Temaki de teste",
            "descricao": "", "preco_centavos": 3600, "fotos": [],
            "opcoes": [{"grupo": "Recheio", "nome": "Recheio de teste", "preco_centavos": 399},
                       {"grupo": "Recheio", "nome": "Outro recheio de teste", "preco_centavos": 399}],
        }], photos)
        self.admin = create_app(self.database, admin_key="admin-ficticio",
                                menu_url="http://192.0.2.10:8080/cardapio").test_client()
        with self.admin.session_transaction() as session:
            session.update(authenticated=True, csrf="csrf-admin")
        self.assertEqual(self.admin.post("/admin/mesas", data={"number": "2", "csrf": "csrf-admin"}).status_code, 303)
        with closing(connect(self.database)) as db:
            product = db.execute("SELECT id, category_id FROM products WHERE name = 'Temaki de teste'").fetchone()
            self.token = db.execute("SELECT token FROM dining_tables WHERE number = 2").fetchone()[0]
        self.assertEqual(self.admin.post(f"/admin/produtos/{product['id']}", data={
            "csrf": "csrf-admin", "name": "Temaki de teste", "category_id": product["category_id"],
            "price": "36,00", "available": "on", "approve_options": "on", "orderable": "on",
            "group_min_0": "1", "group_max_0": "1",
        }).status_code, 303)
        self.product_id = product["id"]
        self.assertEqual(self.admin.post("/admin/mesas/2/abrir", data={"csrf": "csrf-admin"}).status_code, 303)
        with closing(connect(self.database)) as db:
            self.code = db.execute("SELECT access_code FROM service_sessions WHERE table_id = 2").fetchone()[0]
        self.public = create_app(self.database, order_key="pedidos-ficticios").test_client()
        self.url = f"/mesa/{self.token}"
        self.assertIn("Temaki de teste", self.public.get(self.url).get_data(as_text=True))
        with self.public.session_transaction() as session:
            self.csrf = session["order_csrf"]
        response = self.public.post(f"{self.url}/ativar", json={"code": self.code},
                                    headers={"X-Order-Token": self.csrf})
        self.assertEqual(response.status_code, 200)
        self.sid = response.json["session_id"]

    def order(self, *, price=3999, csrf=True, choices=(0,)):
        return self.public.post(f"{self.url}/pedidos", json={
            "key": "a" * 32, "session_id": self.sid, "notes": "Separar itens",
            "items": [{"product": self.product_id, "quantity": 2, "choices": list(choices), "price": price}],
        }, headers={"X-Order-Token": self.csrf} if csrf else {})

    def test_pedido_e_painel_com_deduplicacao_e_validacao_de_preco(self):
        self.assertEqual(self.admin.get("/admin/mesas/1/qr.png").mimetype, "image/png")
        self.assertEqual(self.public.get("/admin/pedidos").status_code, 404)
        self.assertEqual(self.order(csrf=False).status_code, 400)
        self.assertEqual(self.order(price=1).status_code, 409)
        created = self.order()
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json, self.order().json)
        screen = self.admin.get("/admin/pedidos").get_data(as_text=True)
        self.assertIn("Mesa 02", screen)
        self.assertIn("R$ 79,98", screen)
        self.assertIn("Separar itens", screen)
        with closing(connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM table_orders").fetchone()[0], 1)

    def test_usa_limites_do_grupo_e_pede_configuracao_para_cadastros_antigos(self):
        self.assertEqual(self.order(price=3600, choices=()).status_code, 409)
        self.assertEqual(self.order(price=4398, choices=(0, 1)).status_code, 409)
        with closing(connect(self.database)) as db, db:
            category = db.execute("SELECT category_id FROM products WHERE id = ?", (self.product_id,)).fetchone()[0]
            db.execute("DELETE FROM order_option_rules")
        menu = self.public.get(self.url).get_data(as_text=True)
        self.assertNotIn("Temaki de teste", menu)
        self.assertEqual(self.order().status_code, 409)
        fields = {"csrf": "csrf-admin", "name": "Temaki de teste", "category_id": category,
                  "price": "36,00", "available": "on", "approve_options": "on", "orderable": "on"}
        editor = f"/admin/produtos/{self.product_id}"
        self.assertEqual(self.admin.post(editor, data=fields).status_code, 400)
        self.assertEqual(self.admin.post(editor, data=dict(fields, group_min_0="0", group_max_0="2")).status_code, 303)
        self.assertEqual(self.order(price=4398, choices=(0, 1)).status_code, 201)

    def test_pendencias_permanecem_visiveis_depois_de_100_comandas(self):
        self.assertEqual(self.order().status_code, 201)
        with closing(connect(self.database)) as db, db:
            db.execute("UPDATE table_orders SET print_state = 'review' WHERE id = 1")
            db.executemany(
                """INSERT INTO table_orders (table_id, request_key, items_json, notes, total_cents, print_state)
                   SELECT table_id, ?, items_json, '', total_cents, 'sent' FROM table_orders WHERE id = 1""",
                [(f"mais-recente-{number}",) for number in range(101)],
            )
        screen = self.admin.get("/admin/pedidos").get_data(as_text=True)
        self.assertIn("Reimprimir pedido 1</button>", screen)
        self.assertIn("Pedido 102 · Mesa 02", screen)
        self.assertNotIn("Pedido 2 · Mesa 02", screen)

    def test_recuperacao_segura_comanda_pendente_para_conferencia(self):
        self.assertEqual(self.order().status_code, 201)
        backup = backup_database(self.database, self.root / "backups")
        self.assertTrue(process_pending(self.database, "Térmica de teste", dispatch=lambda *_: None))
        restore = self.root / "nova" / "data" / "temakeria.sqlite3"
        self.assertTrue(recover_catalog(backup, restore, restore.parent.parent, confirm=lambda _: "S"))
        self.assertFalse(process_pending(restore, "Térmica de teste", dispatch=lambda *_: self.fail("Imprimiu")))
        with closing(connect(restore, readonly=True)) as db:
            self.assertEqual(db.execute("SELECT print_state FROM table_orders").fetchone()[0], "review")
        with closing(connect(self.database, readonly=True)) as db:
            self.assertEqual(db.execute("SELECT print_state FROM table_orders").fetchone()[0], "sent")

    def test_fila_conserva_dados_apos_falha_e_imprime_a_comanda_uma_vez(self):
        self.assertEqual(self.order().status_code, 201)
        with closing(connect(self.database)) as db, db:
            db.execute("UPDATE products SET name = 'Preço alterado', price_cents = 100 WHERE id = ?", (self.product_id,))
        calls = []
        def unavailable(printer, order):
            raise subprocess.TimeoutExpired("printer", 1)
        with self.assertLogs("temakeria.printing", level="WARNING"):
            self.assertTrue(process_pending(self.database, "Térmica de teste", dispatch=unavailable))
        self.assertFalse(process_pending(self.database, "Térmica de teste"))
        self.assertIn("precisa de conferência", self.admin.get("/admin/pedidos").get_data(as_text=True))
        self.admin.post("/admin/pedidos/1/imprimir", data={"csrf": "csrf-admin"})
        def fake_printer(printer, order):
            calls.append((printer, receipt_lines(order)))
        self.assertTrue(process_pending(self.database, "Térmica de teste", dispatch=fake_printer))
        self.assertFalse(process_pending(self.database, "Térmica de teste", dispatch=fake_printer))
        self.assertEqual(len(calls), 1)
        self.assertIn("2x Temaki de teste", calls[0][1])
        self.assertIn("TOTAL R$ 79,98", calls[0][1])
        backup = backup_database(self.database, self.root / "backups")
        with closing(connect(backup, readonly=True)) as db:
            row = db.execute("SELECT items_json, print_state FROM table_orders").fetchone()
            self.assertEqual(row["print_state"], "sent")
            self.assertEqual(json.loads(row["items_json"])[0]["price_cents"], 3999)

    def test_mesa_pausada_e_impressao_interrompida(self):
        self.assertEqual(self.order().status_code, 201)
        with closing(connect(self.database)) as db, db:
            db.execute("UPDATE table_orders SET print_state = 'sending'")
        recover_interrupted_prints(self.database)
        self.assertFalse(process_pending(self.database, "Térmica de teste"))
        form = {"csrf": "csrf-admin"}
        self.assertEqual(self.admin.post("/admin/mesas/2/ativar", data=form).status_code, 409)
        self.admin.post("/admin/pedidos/1/status", data=dict(form, status="Cancelado", reason="Teste"))
        self.admin.post(f"/admin/atendimentos/{self.sid}/fechar", data=dict(form, subtotal=0))
        self.admin.post("/admin/mesas/2/ativar", data=form)
        self.assertEqual(self.public.get(self.url).status_code, 404)
        self.assertEqual(self.order().status_code, 404)

    def test_liberacao_em_lote_respeita_preco_categoria_e_aprovacao(self):
        with closing(connect(self.database)) as db, db:
            category = db.execute(
                "INSERT INTO categories (name, visible) VALUES ('Oculta', 0)"
            ).lastrowid
            db.execute("INSERT INTO products (category_id, name, price_cents, available) VALUES (?, 'Oculto', 2500, 0)", (category,))
            db.execute("UPDATE products SET price_cents = 2500 WHERE name = 'Combinado Tradicional'")
            db.execute("UPDATE delivery_options SET approved = 0 WHERE product_id = ?", (self.product_id,))
            db.execute("UPDATE products SET available = 0 WHERE id = ?", (self.product_id,))
        path = "/admin/pedidos/liberar-produtos"
        self.assertEqual(self.admin.post(path).status_code, 400)
        for _ in range(2):
            self.assertEqual(self.admin.post(path, data={"csrf": "csrf-admin"}).status_code, 303)
        html = self.public.get(self.url).get_data(as_text=True)
        self.assertIn("Combinado Tradicional", html)
        for name in ("Temaki de teste", "Oculto", "Poke de camarão", "Surpresa do Cheff"):
            self.assertNotIn(name, html)
        with closing(connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT available FROM products WHERE id = ?", (self.product_id,)).fetchone()[0], 0)

    @unittest.skipUnless(sys.platform == "win32", "Usa o spooler do Windows")
    def test_impressora_desconhecida_no_windows(self):
        self.assertEqual(self.order().status_code, 201)
        with closing(connect(self.database, readonly=True)) as db:
            order = db.execute("SELECT o.*, t.number FROM table_orders o JOIN dining_tables t ON t.id = o.table_id").fetchone()
        with self.assertRaises(subprocess.CalledProcessError) as error:
            print_receipt(f"Impressora inexistente {uuid4()}", order)
        self.assertIn(b"Impressora indisponivel", error.exception.stderr)
