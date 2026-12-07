import json
import re
import secrets
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from temakeria import create_app
from temakeria.db import connect, initialize
from temakeria.maintenance import daily_backup
from temakeria.operations import sales_summary
from temakeria.printing import process_pending, receipt_lines, simulate_receipt
from temakeria.recuperar_catalogo import recover_catalog


class SalaoTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "data" / "temakeria.sqlite3"
        initialize(self.path)
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE products SET available=1,price_cents=1234 WHERE id=1")
            db.execute("INSERT INTO order_products VALUES (1)")
            self.url = "/mesa/" + db.execute("SELECT token FROM dining_tables WHERE number=1").fetchone()[0]
        self.public = create_app(self.path, order_key=secrets.token_hex())
        self.admin = create_app(self.path, admin_key=secrets.token_hex()).test_client()
        with self.admin.session_transaction() as session:
            session.update(authenticated=True, csrf="test")
        self.assertEqual(self.post("mesas/1/abrir"), 303)
        with closing(connect(self.path)) as db:
            self.code = db.execute("SELECT access_code FROM service_sessions").fetchone()[0]
        self.item = dict(product=1, quantity=1, choices=[], price=1234, notes="Sem molho")

    def post(self, path, **data):
        return self.admin.post("/admin/" + path, data=dict(data, csrf="test")).status_code

    def phone(self):
        client = self.public.test_client()
        self.assertEqual(client.get(self.url).status_code, 200)
        with client.session_transaction() as session:
            headers = {"X-Order-Token":session["order_csrf"]}
        self.assertEqual(client.post(self.url + "/ativar", json={}, headers=headers).status_code, 200)
        return client, headers

    def send(self, phone, key):
        return phone[0].post(self.url + "/pedidos", json=dict(key=key, session_id=1, items=[self.item]),
                             headers=phone[1]).status_code

    def test_entrada_externa_bloqueada(self):
        client = self.public.test_client()
        client.get(self.url)
        with client.session_transaction() as s:
            headers = {"X-Order-Token": s["order_csrf"]}
        response = client.post(self.url + "/ativar", json={}, headers=headers,
                               environ_overrides={"REMOTE_ADDR": "8.8.8.8"})
        self.assertEqual(response.status_code, 403)

    def test_concorrencia_dois_celulares_e_reenvio(self):
        phones = [self.phone() for _ in range(4)]
        barrier = Barrier(4)
        def send(i):
            barrier.wait(timeout=10)
            return self.send(phones[i], "a" * 32 if i < 3 else "b" * 32)
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sorted(pool.map(send, range(4))), [200,200,201,201])
        for client, _ in phones:
            self.assertEqual(client.get(self.url + "/conta").json["total_cents"], 2468)
        with closing(connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM print_events").fetchone()[0], 2)
        self.assertFalse(self.public.test_client().get(self.url + "/conta").json["authorized"])
        self.item["quantity"] = 2
        self.assertEqual(self.send(phones[0], "a"*32), 409)

    def test_manual_cancelamento_desconto_pagamento_misto_e_relatorios(self):
        phone = self.phone()
        self.assertEqual(self.send(phone, "a"*32), 201)
        add = dict(key="b"*32,items=json.dumps([self.item]))
        for _ in range(2):
            self.assertEqual(self.post("atendimentos/1/pedido", **add), 303)
        self.assertEqual(self.post("pedidos/1/status",status="Cancelado",reason="Cliente desistiu"), 303)
        captured = []
        with patch("temakeria.printing.subprocess.run") as physical:
            self.assertTrue(process_pending(self.path, "Teste", lambda p,o: captured.append(receipt_lines(o))))
            self.assertFalse(process_pending(self.path, "Teste", simulate_receipt))
            physical.assert_not_called()
        self.assertIn("COMANDA 2  MESA 1", captured[0])
        self.assertIn("  Obs.: Sem molho", captured[0])
        path = "atendimentos/1/fechar"
        self.assertEqual(self.post(path, subtotal=1234, cash="12,34"), 409)
        for status in ("Em preparo", "Pronto", "Entregue"):
            self.assertEqual(self.post("pedidos/2/status", status=status), 303)
        self.assertEqual(self.post(path, subtotal=1234, cash="12,35"), 409)
        self.assertEqual(self.post(path, subtotal=1234, cash="12,33", discount="0,01"), 409)
        with closing(connect(self.path)) as db:
            self.assertEqual(sales_summary(db,date.today(),date.today())["total"],0)
        self.assertEqual(self.post(path, subtotal=1234, cash="2",pix="4",credit="3",debit="3",
                                   discount="0,34",reason="Teste"),303)
        self.assertEqual(self.post(path,subtotal=1234, cash="12,34"),409)
        self.assertEqual(self.send(phone,"c"*32),409)
        self.assertEqual(self.post("mesas/1/abrir"),303)
        self.assertEqual(self.send(phone,"d"*32),409)
        self.assertFalse(phone[0].get(self.url+"/conta").json["authorized"])
        initialize(self.path)
        with closing(connect(self.path)) as db:
            report = sales_summary(db, date.today(),date.today())
            self.assertEqual((report["total"],report["average"],report["count"]), (1200,1200,1))
            self.assertEqual(len(report["cancelled"]),1)
            self.assertEqual(len(report["methods"]),4)
            self.assertEqual(db.execute("SELECT count(*) FROM dining_tables").fetchone()[0],10)
        self.assertEqual(self.admin.get("/admin/relatorios?inicio=2026-01-02&fim=2026-01-01").status_code,400)

    def test_cardapio_alterado_e_revisao_de_variacoes(self):
        phone = self.phone()
        with closing(connect(self.path)) as db, db:
            db.execute("UPDATE products SET available=0 WHERE id=1")
        self.assertEqual(self.send(phone, "a"*32),409)
        path = "produtos/1/opcoes"
        html = self.admin.get("/admin/"+path).get_data(as_text=True)
        revision = re.search('name="revision" value="([a-f0-9]+)"', html)[1]
        change = dict(action="save", name="Grande", group="Tamanho", mode="variant", index="0",revision=revision)
        self.assertEqual(self.post(path, **change, price="-5"),400)
        self.assertEqual(self.post(path, **change, price="18,80"),303)
        self.assertEqual(self.post(path, **change, price="18,80"),409)
        self.assertEqual(self.post("produtos/1",category_id=1,name="Teste",available="on",
                                   approve_options="on", orderable="on"),303)
        self.item["price"]=1880
        self.assertEqual(self.send(phone,"b"*32),409)
        self.item["choices"]=[0]
        self.assertEqual(self.send(phone,"c"*32),201)

    def test_backup_diario_recupera_sem_duplicar_fila(self):
        self.assertEqual(self.send(self.phone(),"x"*32),201)
        snapshot = daily_backup(self.path)
        self.assertTrue(snapshot.is_file())
        self.assertIsNone(daily_backup(self.path))
        target = self.path.parent.parent / "restored/data/temakeria.sqlite3"
        recover_catalog(snapshot,target,target.parent.parent,confirm=lambda _: "s")
        initialize(target)
        with closing(connect(target)) as db:
            self.assertEqual(db.execute("SELECT print_state FROM table_orders").fetchone()[0],"review")
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
        self.assertFalse(process_pending(target,"Teste", simulate_receipt))
