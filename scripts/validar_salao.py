"""Jornada em banco efêmero com QR decodificado e spooler simulado."""
import argparse
from contextlib import closing
from io import BytesIO
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import sleep
from urllib.request import urlopen

import zxingcpp
from PIL import Image
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from temakeria.db import connect, initialize
from temakeria.local_access import ensure_local_administrator, panel_access_url


def check(page, title, output, axe=None):
    if axe:
        page.evaluate(axe.read_text(encoding="utf8"))
        issues = page.evaluate("""async () => (await axe.run(document, {runOnly: {type:"tag",
            values:["wcag2a","wcag2aa","wcag21a","wcag21aa","wcag22aa"]}})).violations
            .map(v=>[v.id, v.nodes.length,v.nodes[0].target,v.nodes[0].failureSummary])""")
        print("axe", title, issues, flush=True)
        if issues:
            violations.append(title)
    for width in (320, 360, 390, 430, 768, 1024, 1440, 1920):
        page.set_viewport_size({"width": width, "height": 844 if width < 768 else 960})
        page.evaluate("document.fonts.ready")
        page.evaluate("window.scrollTo(0,0)")
        size = page.evaluate("document.documentElement.scrollWidth")
        assert size <= width, (title, width, size)
        page.screenshot(path=output / f"{title}-{width}.png")
    print(title, "8 larguras OK", flush=True)


violations = []


def journey(browser, database, public, panel, output, axe):
    errors = []
    admin = browser.new_page(viewport={"width": 1440, "height": 960})
    customer = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    for page in (admin, customer):
        page.set_default_timeout(6000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("response", lambda r: errors.append((r.status, r.url.split("/")[3])) if r.status >= 400 else None)
    admin.on("dialog", lambda dialog: dialog.accept())
    admin.goto(panel_access_url(database, int(panel.rsplit(":", 1)[1])))
    expect(admin).to_have_url(panel + "/admin/pedidos")
    customer.goto(public + "/cardapio")
    check(customer, "cardapio", output, axe)
    customer.keyboard.press("Tab")
    assert customer.locator(".skip-menu").evaluate("a => a === document.activeElement")
    customer.keyboard.press("Enter")
    customer.keyboard.press("Tab")
    expect(customer.locator("#busca")).to_be_focused()
    admin.goto(panel + "/admin/mesas")
    expect(admin.locator(".seat img")).to_have_count(10)
    qr = admin.request.get(panel + "/admin/mesas/1/qr.png").body()
    url = zxingcpp.read_barcode(Image.open(BytesIO(qr)).convert("RGB")).text
    assert url.startswith("https://example.org/mesa/")
    admin.goto(panel + "/admin/pedidos")
    customer.goto(url.replace("https://example.org", public))
    check(customer, "mesa", output, axe)
    customer.set_viewport_size({"width": 390, "height": 844})
    expect(customer.locator("#table-message")).to_contain_text("abrir a mesa")
    admin.locator(".seat").first.get_by_text("Abrir mesa").click()
    expect(customer.locator('[name="code"]')).to_have_count(0)
    expect(customer.locator("#activate-table")).to_have_count(0)
    expect(customer.locator("#open-account")).to_be_visible(timeout=12000)
    customer.locator('[data-choose]').first.click()
    customer.locator('#customize-dish textarea').fill("Sem cebolinha")
    customer.locator('#customize-dish [name=quantity]').fill("2")
    customer.locator('#customize-dish button').click()
    customer.reload()
    customer.locator("#open-cart").click()
    expect(customer.locator("#order-total")).to_contain_text("25,00")
    customer.screenshot(path=output / "carrinho.png")
    customer.locator("#submit-order button").click()
    expect(customer.locator("#cart-confirmation")).to_be_visible()
    customer.locator("#confirmed-account").click()
    expect(customer.locator("#account-total")).to_contain_text("25,00")
    with closing(connect(database, readonly=True)) as db:
        for _ in range(50):
            if db.execute("SELECT print_state FROM table_orders").fetchone()[0] == "sent":
                break
            sleep(.1)
        assert [x[0] for x in db.execute("SELECT state FROM print_events ORDER BY id")] == ["pending","sending","sent"]
    admin.goto(panel + "/admin/pedidos")
    expect(admin.locator(".ticket")).to_contain_text("Sem cebolinha")
    check(admin, "atendimento", output, axe)
    admin.set_viewport_size({"width": 1440,"height": 960})
    admin.locator(".ticket").get_by_text("Ver conta").click()
    for status in ("Em preparo", "Pronto", "Entregue"):
        admin.locator(f'button[name=status][value="{status}"]').click()
    customer.locator("#refresh-account").click()
    expect(customer.locator("#account-orders")).to_contain_text("Entregue")
    customer.screenshot(path=output / "conta.png")
    admin.locator("#settle [name=pix]").fill("15")
    admin.locator("#settle [name=cash]").fill("10")
    check(admin, "caixa", output, axe)
    admin.locator("#settle button").click()
    expect(admin.locator(".seat").first).to_contain_text("Livre")
    admin.goto(panel + "/admin/relatorios")
    expect(admin.locator(".metrics").first).to_contain_text("25,00")
    check(admin, "relatorios", output, axe)
    with closing(connect(database, readonly=True)) as db:
        assert db.execute("SELECT sum(amount_cents) FROM payments").fetchone()[0] == 2500
        assert not db.execute("SELECT 1 FROM service_sessions WHERE closed_at IS NULL").fetchone()
    assert not errors, errors
    print("QR, conta, fila simulada, entrega, Pix + dinheiro, liberação e relatório OK")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--chromium")
    parser.add_argument("--axe", type=Path)
    parser.add_argument("--saida", type=Path, required=True)
    args = parser.parse_args()
    args.saida.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory() as temp, sync_playwright() as pw:
        database = Path(temp) / "data/teste-pedidos.sqlite3"
        initialize(database)
        ensure_local_administrator(database)
        with closing(connect(database)) as db, db:
            db.execute("UPDATE products SET available=1,price_cents=1250 WHERE id IN (3,4,5,6)")
            db.execute("INSERT INTO order_products SELECT id FROM products WHERE id IN (3,4,5,6)")
        with socket.socket() as a, socket.socket() as b:
            a.bind(("127.0.0.1",0))
            b.bind(("127.0.0.1",0))
            p,q = a.getsockname()[1],b.getsockname()[1]
        public,panel = f"http://127.0.0.1:{p}",f"http://127.0.0.1:{q}"
        process = subprocess.Popen([sys.executable, "-m","temakeria","--database",str(database),
            "serve","--local-access","--demo-orders","--public-host","127.0.0.1","--public-port",str(p),
            "--admin-port",str(q),"--menu-url","https://example.org/cardapio"],cwd=ROOT)
        try:
            for _ in range(50):
                try:
                    with urlopen(public+"/cardapio",timeout=1):
                        break
                except OSError:
                    if process.poll() is not None:
                        raise
                    sleep(.1)
            browser = pw.chromium.launch(executable_path=args.chromium)
            try:
                journey(browser,database,public,panel,args.saida,args.axe)
                assert not violations, violations
            finally:
                browser.close()
        finally:
            process.terminate()
            process.wait(timeout=10)


if __name__ == "__main__":
    main()
