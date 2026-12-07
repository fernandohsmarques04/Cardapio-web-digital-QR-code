"""Recupera uma cópia de um catálogo anterior em uma pasta ainda sem banco."""

import os
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from .db import backup_database, check_catalog_schema, connect


def select_source():
    print("Escolha temakeria.sqlite3 na pasta data da instalação anterior ou um arquivo em backups.")
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError:
        return prompt_source()

    try:
        window = tk.Tk()
    except tk.TclError:
        return prompt_source()
    try:
        window.withdraw()
        window.attributes("-topmost", True)
        selected = filedialog.askopenfilename(parent=window, title="Escolha o catálogo anterior",
                                            filetypes=[("Catálogo SQLite", "*.sqlite3")])
        return Path(selected) if selected else None
    finally:
        window.destroy()


def prompt_source():
    selected = input("Cole o caminho completo do arquivo SQLite ou pressione Enter para cancelar: ")
    selected = selected.strip().strip('"')
    return Path(selected) if selected else None


def check_destination(destination):
    files = [destination, *(destination.with_name(destination.name + suffix)
                             for suffix in ("-wal", "-shm", "-journal"))]
    if any(path.exists() or path.is_symlink() for path in files):
        raise FileExistsError("Esta pasta já tem dados. Extraia o ZIP em outra pasta para recuperar o catálogo.")


def recover_catalog(source, destination, root, *, confirm=input):
    check_destination(destination)
    source = source.resolve(strict=True)
    if source.name.casefold() == "teste-pedidos.sqlite3":
        raise ValueError("Escolha o catálogo normal ou um backup, pois este é o arquivo de demonstração.")

    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".recuperar-") as staging:
        snapshot = backup_database(source, Path(staging))
        with closing(connect(snapshot, readonly=True)) as db:
            check_catalog_schema(db)
            total, available = db.execute("SELECT count(*), coalesce(sum(available), 0) FROM products").fetchone()
        print(f"Arquivo escolhido: {source}")
        print(f"Catálogo encontrado: {total} produtos cadastrados, {available} disponíveis.")
        if confirm("Copiar este catálogo para a nova pasta? [S/N] ").strip().casefold() != "s":
            return False
        check_destination(destination)
        with closing(connect(snapshot)) as db, db:
            tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for table in ("local_admin_tickets", "panel_sessions"):
                if table in tables:
                    db.execute(f"DELETE FROM {table}")
            if "table_orders" in tables:
                changed = db.execute(
                    "UPDATE table_orders SET print_state = 'review' WHERE print_state IN ('pending', 'sending')"
                ).rowcount
                if changed:
                    print(f"{changed} comandas aguardam conferência no painel antes de imprimir.")
        if os.name == "nt":
            snapshot.rename(destination)  # No Windows, rename falha se o destino já existir.
        else:
            os.link(snapshot, destination)

    if source.parent.name.casefold() in {"data", "backups"}:
        for name in ("endereco-cardapio.txt", "impressora-comandas.txt"):
            try:
                content = (source.parent.parent / name).read_bytes()
                with (root / name).open("xb") as local:
                    local.write(content)
            except (FileNotFoundError, FileExistsError):
                pass
            except OSError:
                print(f"Ajuste {name} com Configurar-Pedidos.cmd.")
    print(f"Cópia recuperada com {total} produtos. Abra Iniciar-Temakeria.cmd nesta pasta.")
    return True
