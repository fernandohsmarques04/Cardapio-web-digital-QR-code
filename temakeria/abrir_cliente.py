"""Atalho local para visualizar o cardápio sem abrir um atendimento."""
import os
import sqlite3
import sys
import webbrowser
from contextlib import closing
from urllib.request import build_opener, ProxyHandler

from . import ROOT
from .db import connect


def customer_url(root, demo=False):
    database = root / "data" / ("teste-pedidos.sqlite3" if demo else "temakeria.sqlite3")
    port = 8180 if demo else int(os.environ.get("TEMAKERIA_PUBLIC_PORT", "8080"))
    with closing(connect(database, readonly=True)) as db:
        table = db.execute("SELECT token FROM dining_tables WHERE active=1 ORDER BY number LIMIT 1").fetchone()
    if not table:
        raise ValueError("Sem mesas ativas")
    url = f"http://127.0.0.1:{port}/mesa/{table['token']}"
    with build_opener(ProxyHandler({})).open(url, timeout=4) as response:
        if b'id="open-cart"' not in response.read():
            raise ValueError("Cardápio de mesa indisponível")
    return url


if __name__ == "__main__":
    demo = "--teste" in sys.argv
    try:
        if not webbrowser.open(customer_url(ROOT, demo)):
            sys.exit("Confira o navegador padrão do Windows.")
    except (ValueError, sqlite3.Error, OSError):
        launcher = "Testar-Pedidos.cmd" if demo else "Iniciar-Temakeria.cmd"
        sys.exit(f"Abra {launcher} e confira se há uma mesa ativa.")
