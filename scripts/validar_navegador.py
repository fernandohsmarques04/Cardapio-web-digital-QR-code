"""Validação de ponta a ponta em Chromium com catálogo efêmero e dois servidores locais."""
import argparse
from contextlib import closing, contextmanager
from io import BytesIO
from pathlib import Path
import secrets
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import urlopen

from PIL import Image
from playwright.sync_api import expect, sync_playwright
from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from temakeria.db import connect, initialize


def preparar_banco(path, senha):
    initialize(path)
    with closing(connect(path)) as db, db:
        db.execute(
            "INSERT INTO administrator (id, password_hash, session_key) VALUES (1, ?, ?)",
            (generate_password_hash(senha), secrets.token_hex(32)),
        )
        db.execute(
            """UPDATE products SET available = 1, price_cents = 4590
               WHERE name IN ('Poke de salmão', 'Poke de camarão', 'Combinado Tradicional')"""
        )


@contextmanager
def servir(path):
    with socket.socket() as s1, socket.socket() as s2:
        s1.bind(("127.0.0.1", 0))
        s2.bind(("127.0.0.1", 0))
        portas = s1.getsockname()[1], s2.getsockname()[1]
    urls = [f"http://127.0.0.1:{p}" for p in portas]
    processo = subprocess.Popen(
        [sys.executable, "-m", "temakeria", "--database", str(path), "serve",
         "--public-host", "127.0.0.1", "--public-port", str(portas[0]),
         "--admin-port", str(portas[1]), "--menu-url", "https://example.org/cardapio"],
        cwd=ROOT,
    )
    try:
        for url in [urls[0] + "/cardapio", urls[1] + "/admin/entrar"]:
            prazo = monotonic() + 10
            while True:
                try:
                    with urlopen(url, timeout=1):
                        break
                except URLError:
                    if processo.poll() is not None or monotonic() >= prazo:
                        raise
                    sleep(0.1)
        yield urls
    finally:
        processo.terminate()
        processo.wait(timeout=10)


def conferir_largura(page):
    tamanho = page.evaluate("({largura: innerWidth, pagina: document.documentElement.scrollWidth})")
    assert tamanho["pagina"] <= page.viewport_size["width"] and tamanho["largura"] <= page.viewport_size["width"], f"Rolagem horizontal em {page.url}: {tamanho}"


def capturar(page, destino):
    # Aguarda as imagens visíveis em vez de registrar uma miniatura ainda em branco.
    page.evaluate("""async () => {
        await document.fonts.ready;
        const visiveis = [...document.images].filter(im => {
            const r = im.getBoundingClientRect();
            return r.bottom > 0 && r.top < innerHeight && r.width > 0;
        });
        await Promise.all(visiveis.map(im => im.decode()));
    }""")
    with Image.open(BytesIO(page.screenshot())) as imagem:
        imagem.save(destino, "WEBP", quality=88, method=6)


def entrar(page, url, senha):
    page.goto(url + "/admin")
    page.locator('[name="password"]').fill(senha)
    page.get_by_role("button", name="Entrar").click()
    expect(page).to_have_url(url + "/admin")


def testar_cardapio(page):
    pratos = page.locator(".dish:visible")
    expect(pratos).to_have_count(4)
    page.get_by_role("link", name="Pokes", exact=True).click()
    expect(pratos).to_have_count(2)
    busca = page.get_by_role("searchbox", name="Buscar no cardápio")
    busca.fill("salmao")
    expect(pratos).to_have_count(1)
    expect(pratos).to_contain_text("Poke de salmão")
    busca.fill("produto inexistente")
    expect(page.get_by_text("Nenhum prato encontrado.")).to_be_visible()
    page.get_by_role("button", name="Ver todos os pratos").click()
    expect(pratos).to_have_count(4)
    expect(busca).to_be_focused()


def testar_painel(page, painel, publico, formato):
    nome = f"Especial de teste {formato}"
    categoria = f"Categoria de teste {formato}"
    filtro = page.get_by_role("search")
    filtro.get_by_label("Nome do produto").fill("poke")
    filtro.locator("select[name=categoria]").select_option(label="Pokes")
    filtro.locator("select[name=estado]").select_option("publicado")
    filtro.get_by_role("button", name="Filtrar").click()
    expect(page.locator(".products li")).to_have_count(2)
    page.get_by_role("link", name="Limpar filtros").click()

    with page.expect_download() as transferencia:
        page.get_by_role("link", name="Baixar QR Code").click()
    with Image.open(transferencia.value.path()) as qr:
        assert qr.format == "PNG"
        qr.verify()

    page.get_by_role("link", name="Nova categoria").click()
    page.get_by_label("Nome", exact=True).fill(categoria)
    page.get_by_role("button", name="Salvar categoria").click()
    page.get_by_role("link", name="Novo produto").click()
    conferir_largura(page)
    page.get_by_label("Nome", exact=True).fill(nome)
    page.locator("select[name=category_id]").select_option(label=categoria)
    page.get_by_label("Descrição").fill("Porção usada na validação local.")
    page.locator('input[name="price"]').fill("49,90")
    page.locator('input[name="photo"]').set_input_files(ROOT / "assets" / "poke-salmao.webp")
    page.locator('input[name="available"]').check()
    page.get_by_role("button", name="Salvar produto").click()

    cardapio = page.context.new_page()
    cardapio.goto(publico + "/cardapio")
    prato = cardapio.locator(".dish").filter(has=cardapio.get_by_role("heading", name=nome))
    expect(prato).to_contain_text("49,90")
    expect(prato.locator("img")).to_have_count(1)
    assert prato.locator("img").evaluate("im => im.decode().then(() => im.naturalWidth > 0)")

    page.get_by_role("button", name="Pausar " + nome).click()
    cardapio.reload()
    expect(prato).to_have_count(0)
    page.get_by_role("button", name="Disponibilizar " + nome).click()
    page.get_by_role("link", name="Editar produto " + nome).click()
    page.locator('input[name="price"]').fill("56,50")
    page.locator('input[name="remove_photo"]').check()
    page.get_by_role("button", name="Salvar produto").click()
    cardapio.reload()
    expect(prato).to_contain_text("56,50")
    expect(prato.locator("img")).to_have_count(0)

    page.get_by_role("link", name="Editar categoria " + categoria).click()
    page.locator('input[name="visible"]').uncheck()
    page.get_by_role("button", name="Salvar categoria").click()
    cardapio.reload()
    expect(prato).to_have_count(0)
    cardapio.close()
    page.get_by_role("button", name="Sair").click()
    page.goto(painel + "/admin")
    expect(page.get_by_label("Senha")).to_be_visible()


def executar(args):
    with TemporaryDirectory(prefix="temakeria-browser-") as temp, sync_playwright() as p:
        senha = secrets.token_urlsafe(28)
        args.saida.mkdir(parents=True, exist_ok=True)
        browser = p.chromium.launch(executable_path=args.chromium)
        try:
            print(f"Chromium {browser.version}", flush=True)
            erros = []
            for formato, largura, altura in [("desktop", 1440, 960), ("mobile", 390, 844)]:
                path = Path(temp) / f"{formato}.sqlite3"
                preparar_banco(path, senha)
                with servir(path) as (publico, painel):
                    with browser.new_context(viewport={"width": largura, "height": altura},
                                             locale="pt-BR", has_touch=formato == "mobile",
                                             is_mobile=formato == "mobile") as contexto:
                        page = contexto.new_page()
                        page.on("pageerror", lambda exc: erros.append(str(exc)))
                        assert page.goto(publico + "/cardapio").status == 200
                        conferir_largura(page)
                        capturar(page, args.saida / f"cardapio-{formato}.webp")
                        testar_cardapio(page)
                        entrar(page, painel, senha)
                        conferir_largura(page)
                        capturar(page, args.saida / f"painel-{formato}.webp")
                        testar_painel(page, painel, publico, formato)
                        print(f"OK {formato} {largura} × {altura}", flush=True)
            assert not erros, erros
        finally:
            browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saida", type=Path, required=True)
    parser.add_argument("--chromium", help="Executável local, se usar um Chromium já instalado.")
    executar(parser.parse_args())
