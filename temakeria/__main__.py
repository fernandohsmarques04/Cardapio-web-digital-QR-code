import argparse
import hashlib
import hmac
import json
import getpass
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import webbrowser
from contextlib import closing
from ipaddress import ip_address
from pathlib import Path
from threading import Event, Thread
from urllib.parse import urlsplit

from waitress import create_server
from werkzeug.security import generate_password_hash

from . import ROOT, create_app
from .configurar_pedidos import configure, detect_windows_devices, prepare_demo
from .db import backup_database, connect, initialize
from .local_access import ensure_local_administrator, panel_access_url
from .maintenance import backup_loop, before_upgrade, setup_logging
from .printing import print_loop, recover_interrupted_prints
from .recuperar_catalogo import check_destination, recover_catalog, select_source


def is_menu_host(host):
    if not host:
        return False
    host = host.rstrip(".").lower()
    if host == "localhost" or host.endswith(".localhost"):
        return False
    try:
        address = ip_address(host)
    except ValueError:
        return bool(host)
    address = getattr(address, "ipv4_mapped", None) or address
    return not (address.is_loopback or address.is_unspecified or address.is_multicast)


def menu_address(value):
    try:
        parts = urlsplit(value)
        valid = (
            parts.scheme in {"http", "https"} and is_menu_host(parts.hostname)
            and parts.port != 0
            and parts.username is None and parts.password is None
            and parts.path in {"", "/", "/cardapio", "/cardapio/"}
            and not parts.query and not parts.fragment
            and not any(char.isspace() for char in value)
        )
        if valid:
            return f"{parts.scheme}://{parts.netloc}/cardapio"
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("informe uma URL HTTP(S) acessível pelo celular")


def configure_password(database, parser, *, replace):
    password = getpass.getpass("Senha do painel (mínimo de 12 caracteres): ")
    if not 12 <= len(password) <= 128:
        parser.error("a senha deve ter entre 12 e 128 caracteres")
    if password != getpass.getpass("Repita a senha: "):
        parser.error("as senhas são diferentes")

    conflict = "DO NOTHING"
    if replace:
        conflict = "DO UPDATE SET password_hash = excluded.password_hash, session_key = excluded.session_key"
    with closing(connect(database)) as db, db:
        result = db.execute(
            f"""INSERT INTO administrator (id, password_hash, session_key) VALUES (1, ?, ?)
                ON CONFLICT(id) {conflict}""",
            (generate_password_hash(password), secrets.token_hex(32)),
        )
        if replace:
            db.execute("DELETE FROM local_admin_tickets")
    if result.rowcount:
        print("Senha do painel configurada.")


def admin_credentials(database):
    with closing(connect(database)) as db:
        return db.execute("SELECT session_key FROM administrator WHERE id = 1").fetchone()


def main():
    try:
        default_admin_port = int(os.environ.get("TEMAKERIA_ADMIN_PORT", "8081"))
        default_public_port = int(os.environ.get("TEMAKERIA_PUBLIC_PORT", "8080"))
        if not 1 <= default_admin_port <= 65535 or not 1 <= default_public_port <= 65535:
            raise ValueError
    except ValueError:
        sys.exit("Confira TEMAKERIA_PUBLIC_PORT e TEMAKERIA_ADMIN_PORT (1 a 65535).")
    parser = argparse.ArgumentParser(description="Cardápio local da Temakeria")
    parser.add_argument("--database", type=Path, default=ROOT / "data" / "temakeria.sqlite3")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-admin", help="Define ou troca a senha do painel")
    commands.add_parser("configurar-pedidos", help="Configura o QR e a impressora no Windows")
    recover = commands.add_parser("recuperar-catalogo", help="Copia um catálogo anterior para uma pasta nova")
    recover.add_argument("--origem", type=Path, help="Arquivo SQLite anterior ou backup")
    backup = commands.add_parser("backup", help="Salva uma cópia do catálogo e das fotos")
    backup.add_argument("--destino", type=Path, default=ROOT / "backups")
    open_panel = commands.add_parser("abrir-painel", help="Abre o painel local no navegador")
    open_panel.add_argument("--demo-orders", action="store_true", help="Abre o painel de demonstração")
    serve = commands.add_parser("serve", help="Inicia o cardápio e o painel")
    serve.add_argument("--public-host", default="0.0.0.0")
    serve.add_argument("--public-port", type=int, default=default_public_port)
    serve.add_argument("--admin-port", type=int, default=default_admin_port)
    serve.add_argument("--menu-url", type=menu_address, default=os.environ.get("TEMAKERIA_MENU_URL"))
    serve.add_argument("--setup-admin", action="store_true", help="Pede uma senha na primeira execução")
    serve.add_argument("--local-access", action="store_true", help="Usa o acesso do iniciador em loopback")
    serve.add_argument("--open-panel", action="store_true", help="Abre o painel no navegador padrão")
    serve.add_argument("--demo-orders", action="store_true", help="Usa um catálogo isolado de demonstração")
    args = parser.parse_args()

    if args.command == "configurar-pedidos":
        if sys.platform != "win32":
            parser.error("abra Configurar-Pedidos.cmd no Windows")
        try:
            configure(ROOT, *detect_windows_devices())
        except (OSError, UnicodeError, subprocess.SubprocessError, json.JSONDecodeError, EOFError) as error:
            parser.exit(1, f"Não foi possível configurar os pedidos: {error}\n")
        return

    if args.command == "recuperar-catalogo":
        try:
            check_destination(args.database)
            source = args.origem or select_source()
            if source is not None:
                recover_catalog(source, args.database, ROOT)
        except (OSError, ValueError, sqlite3.Error, EOFError) as error:
            parser.exit(1, f"Não foi possível recuperar o catálogo: {error}\n")
        return

    if args.command == "backup":
        if not args.database.is_file():
            parser.error("inicie a Temakeria e configure o painel antes de fazer o backup")
        try:
            snapshot = backup_database(args.database, args.destino)
        except (OSError, sqlite3.Error) as error:
            parser.exit(1, f"Falha ao gerar o backup: {error}\n")
        print(f"Backup criado em {snapshot.resolve()}")
        return

    if args.command == "abrir-painel":
        database = args.database.with_name("teste-pedidos.sqlite3") if args.demo_orders else args.database
        if not database.is_file():
            parser.error("inicie a Temakeria antes de abrir o painel")
        try:
            url = panel_access_url(database, default_admin_port)
        except (OSError, sqlite3.Error):
            parser.error("inicie a Temakeria com o iniciador desta versão antes de abrir o painel")
        if not webbrowser.open(url):
            parser.error("não foi possível abrir o navegador padrão")
        return

    if args.command == "serve" and (not 1 <= args.public_port <= 65535 or
            not 1 <= args.admin_port <= 65535 or args.admin_port == args.public_port):
        parser.error("Escolha duas portas diferentes entre 1 e 65535.")
    demo = args.command == "serve" and args.demo_orders
    if args.command == "serve" and sys.platform == "win32":
        for port in (args.public_port, args.admin_port):
            try:
                with socket.socket() as probe:
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                    probe.bind(("0.0.0.0", port))
            except OSError:
                parser.error(f"Porta {port} ocupada. Use a janela já aberta ou encerre o servidor anterior.")
    if demo:
        args.database = args.database.with_name("teste-pedidos.sqlite3")
    try:
        if not demo:
            before_upgrade(args.database)
        initialize(args.database)
        if demo:
            prepare_demo(args.database)
    except (OSError, sqlite3.Error) as error:
        parser.exit(1, f"Falha ao abrir o catálogo: {error}\n")
    if args.command == "init-admin":
        configure_password(args.database, parser, replace=True)
        print("Reinicie o servidor se ele estiver em execução.")
        return

    address_file = ROOT / "endereco-cardapio.txt"
    using_local_address = args.menu_url is None and address_file.exists()
    if using_local_address:
        try:
            address = address_file.read_text(encoding="utf-8-sig").strip()
            if address:
                args.menu_url = menu_address(address)
        except (OSError, UnicodeError, argparse.ArgumentTypeError) as error:
            parser.error(f"confira {address_file.name}: {error}")

    if demo and using_local_address and args.menu_url:
        from urllib.parse import urlunsplit
        parts = urlsplit(args.menu_url)
        if parts.scheme == "http" and parts.hostname and ":" not in parts.hostname:
            args.menu_url = urlunsplit(("http", f"{parts.hostname}:{args.public_port}", "/cardapio", "", ""))
        else:
            args.menu_url = None
    credentials = admin_credentials(args.database)
    if credentials is None and args.setup_admin:
        if args.local_access:
            ensure_local_administrator(args.database)
        else:
            configure_password(args.database, parser, replace=False)
        credentials = admin_credentials(args.database)
    if credentials is None:
        parser.error("abra Iniciar-Temakeria.cmd ou configure a senha com python -m temakeria init-admin")

    order_key = hmac.new(credentials["session_key"].encode(), b"pedidos-de-mesa", hashlib.sha256).hexdigest()
    public = create_server(
        create_app(args.database, order_key=order_key), host=args.public_host, port=args.public_port,
        max_request_body_size=64 * 1024,
    )
    panel = create_app(args.database, admin_key=credentials["session_key"], menu_url=args.menu_url,
                       local_access=args.local_access)
    panel.config.update(SIMULATED_PRINT=demo, PUBLIC_PORT=args.public_port)
    admin = create_server(
        panel,
        host="127.0.0.1", port=args.admin_port, max_request_body_size=9 * 1024 * 1024,
    )
    browser_host = "127.0.0.1" if args.public_host == "0.0.0.0" else args.public_host
    if ":" in browser_host:
        browser_host = f"[{browser_host}]"
    menu_url = args.menu_url or f"http://{browser_host}:{args.public_port}/cardapio"
    panel_url = f"http://127.0.0.1:{args.admin_port}/admin"
    if demo:
        print("Demonstração: banco de teste separado, Mesa 1 e Temaki de demonstração.")
    print(f"Cardápio: {menu_url}")
    print(f"Painel:   {panel_url}", flush=True)
    setup_logging(args.database)
    recover_interrupted_prints(args.database)
    printing_stopped = Event()
    Thread(target=print_loop, args=(args.database, printing_stopped, demo), daemon=True).start()
    if not demo:
        Thread(target=backup_loop, args=(args.database, printing_stopped), daemon=True).start()
    Thread(target=admin.run, daemon=True).start()
    try:
        if args.open_panel:
            browser_url = panel_access_url(args.database, args.admin_port) if args.local_access else panel_url
            Thread(target=webbrowser.open, args=(browser_url,), daemon=True).start()
        public.run()
    finally:
        printing_stopped.set()
        admin.close()
        public.close()


if __name__ == "__main__":
    main()
