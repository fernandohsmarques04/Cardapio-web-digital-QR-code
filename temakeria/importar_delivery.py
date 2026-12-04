"""Importa a cópia revisada do catálogo Delivery In Box para o SQLite local."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from zipfile import BadZipFile, ZipFile

from . import ROOT
from .db import backup_database, connect

PACOTE = ROOT / "catalogo_delivery"


def carregar_catalogo(database, produtos, fotos):
    """Acrescenta produtos desativados, preservando os cadastros existentes."""
    novos = 0
    with closing(connect(database)) as db, db, ZipFile(fotos) as imagens:
        db.execute("BEGIN IMMEDIATE")
        categorias = {
            row["name"].casefold(): row["id"]
            for row in db.execute("SELECT id, name FROM categories")
        }
        existentes = {
            (row["category_id"], row["name"].casefold())
            for row in db.execute("SELECT category_id, name FROM products")
        }
        for produto in produtos:
            categoria = produto["categoria"]
            chave_categoria = categoria.casefold()
            if chave_categoria not in categorias:
                categorias[chave_categoria] = db.execute(
                    "INSERT INTO categories (name, visible) VALUES (?, 1)", (categoria,),
                ).lastrowid
            category_id = categorias[chave_categoria]
            chave_produto = category_id, produto["nome"].casefold()
            if chave_produto in existentes:
                continue
            nome_foto = next(iter(produto["fotos"]), None)
            foto = imagens.read(nome_foto) if nome_foto else None
            db.execute(
                """INSERT INTO products
                   (category_id, name, description, price_cents, available, photo)
                   VALUES (?, ?, ?, ?, 0, ?)""",
                (category_id, produto["nome"], produto["descricao"], produto["preco_centavos"], foto),
            )
            novos += 1
            existentes.add(chave_produto)
    return novos


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=ROOT / "data" / "temakeria.sqlite3")
    args = parser.parse_args()
    if not args.database.is_file():
        parser.error("inicie a Temakeria e configure o painel antes de importar o catálogo")

    try:
        produtos = json.loads((PACOTE / "catalogo.json").read_text(encoding="utf-8"))["produtos"]
        fotos = PACOTE / "fotos.zip"
        with ZipFile(fotos) as imagens:
            for produto in produtos:
                for nome in produto["fotos"]:
                    if not re.fullmatch(r"[0-9]+\.webp", nome):
                        raise ValueError("nome de foto inválido no catálogo")
                    imagens.getinfo(nome)
        backup = backup_database(args.database, ROOT / "backups")
        novos = carregar_catalogo(args.database, produtos, fotos)
    except (OSError, sqlite3.Error, ValueError, KeyError, BadZipFile) as error:
        parser.exit(1, f"Falha ao importar o catálogo: {error}\n")
    print(f"Backup criado em {backup}")
    print(f"{novos} produtos adicionados como indisponíveis. Confira preços e opções no painel.")


if __name__ == "__main__":
    main()
