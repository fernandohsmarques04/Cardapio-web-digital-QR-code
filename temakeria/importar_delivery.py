"""Importa a cópia revisada do catálogo Delivery In Box para o SQLite local."""

import argparse
from io import BytesIO
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from zipfile import BadZipFile, ZipFile

from PIL import Image

from . import ROOT
from .db import backup_database, connect

PACOTE = ROOT / "catalogo_delivery"


def validar_catalogo(produtos, fotos):
    if not isinstance(produtos, list):
        raise ValueError("a lista de produtos é inválida")
    ids = set()
    referencias = set()
    for produto in produtos:
        if not isinstance(produto, dict):
            raise ValueError("produto inválido no catálogo")
        codigo = produto["id_origem"]
        if not isinstance(codigo, str) or not re.fullmatch(r"[a-zA-Z0-9]{1,32}", codigo) or codigo in ids:
            raise ValueError("identificador de origem inválido ou repetido")
        ids.add(codigo)
        for campo, minimo, maximo in (("categoria", 1, 80), ("nome", 1, 120), ("descricao", 0, 1000)):
            valor = produto[campo]
            if not isinstance(valor, str) or not minimo <= len(valor.strip()) <= maximo or len(valor) > maximo:
                raise ValueError(f"{campo} inválido no produto {codigo}")
        preco = produto["preco_centavos"]
        if preco is not None and (type(preco) is not int or not 0 <= preco <= 999_999_999):
            raise ValueError(f"preço inválido no produto {codigo}")
        if not isinstance(produto["fotos"], list):
            raise ValueError(f"lista de fotos inválida no produto {codigo}")
        for nome in produto["fotos"]:
            if not isinstance(nome, str) or not re.fullmatch(r"[0-9]+\.webp", nome):
                raise ValueError(f"nome de foto inválido no produto {codigo}")
            referencias.add(nome)

    with ZipFile(fotos) as imagens:
        for nome in sorted(referencias):
            if imagens.getinfo(nome).file_size > 8 * 1024 * 1024:
                raise ValueError(f"foto acima de 8 MB: {nome}")
            with Image.open(BytesIO(imagens.read(nome)), formats=["WEBP"]) as foto:
                if foto.width * foto.height > 24_000_000:
                    raise ValueError(f"foto acima de 24 megapixels: {nome}")
                foto.load()


def carregar_catalogo(database, produtos, fotos):
    """Acrescenta produtos desativados, preservando os cadastros existentes."""
    validar_catalogo(produtos, fotos)
    novos = 0
    with closing(connect(database)) as db, db, ZipFile(fotos) as imagens:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS delivery_imports (
            source_id TEXT PRIMARY KEY,
            product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE
        )""")
        importados = {row["source_id"] for row in db.execute("SELECT source_id FROM delivery_imports")}
        categorias = {
            row["name"].casefold(): row["id"]
            for row in db.execute("SELECT id, name FROM categories")
        }
        existentes = {}
        for row in db.execute("SELECT id, category_id, name FROM products ORDER BY id"):
            existentes.setdefault((row["category_id"], row["name"].casefold()), row["id"])

        for produto in produtos:
            codigo = produto["id_origem"]
            if codigo in importados:
                continue
            categoria = produto["categoria"]
            chave_categoria = categoria.casefold()
            if chave_categoria not in categorias:
                categorias[chave_categoria] = db.execute(
                    "INSERT INTO categories (name, visible) VALUES (?, 1)", (categoria,),
                ).lastrowid
            category_id = categorias[chave_categoria]
            chave_produto = category_id, produto["nome"].casefold()
            product_id = existentes.get(chave_produto)
            if product_id is None:
                nome_foto = next(iter(produto["fotos"]), None)
                foto = imagens.read(nome_foto) if nome_foto else None
                product_id = db.execute(
                    """INSERT INTO products
                       (category_id, name, description, price_cents, available, photo)
                       VALUES (?, ?, ?, ?, 0, ?)""",
                    (category_id, produto["nome"], produto["descricao"], produto["preco_centavos"], foto),
                ).lastrowid
                novos += 1
                existentes[chave_produto] = product_id
            db.execute("INSERT INTO delivery_imports VALUES (?, ?)", (codigo, product_id))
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
        backup = backup_database(args.database, ROOT / "backups")
        novos = carregar_catalogo(args.database, produtos, fotos)
    except (OSError, sqlite3.Error, ValueError, KeyError, BadZipFile, Image.DecompressionBombError) as error:
        parser.exit(1, f"Falha ao importar o catálogo: {error}\n")
    print(f"Backup criado em {backup}")
    print(f"{novos} produtos adicionados como indisponíveis. Confira preços e opções no painel.")


if __name__ == "__main__":
    main()
