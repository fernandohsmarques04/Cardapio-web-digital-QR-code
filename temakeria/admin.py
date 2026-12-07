import hashlib
import json
import hmac
import io
import os
import re
import secrets
import sqlite3
import unicodedata
from collections import Counter
from functools import wraps

import qrcode
from flask import (
    Blueprint, abort, current_app, flash, g, redirect, render_template, request, send_file,
    session, url_for,
)
from PIL import Image, ImageOps
from werkzeug.security import check_password_hash

from . import product_photo
from .db import delivery_options, get_db
from .local_access import consume_ticket
from .staff import ROLES, audit, end_session, has_staff, restore_identity, save_staff, start_session

admin = Blueprint("admin", __name__, url_prefix="/admin")
PRICE_PATTERN = re.compile(r"([0-9]{1,7})(?:[,.]([0-9]{1,2}))?")


@admin.before_request
def verify_request():
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        expected = session.get("csrf", "")
        supplied = request.headers.get("X-CSRF-Token") or request.form.get("csrf", "")
        if not expected or not hmac.compare_digest(expected.encode(), supplied.encode()):
            abort(400)
    restore_identity(get_db())
    if request.endpoint not in {"admin.login", "admin.local_login"} and not g.get("role"):
        return redirect(url_for("admin.login"))


@admin.app_context_processor
def form_helpers():
    def csrf_token():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        return session["csrf"]

    return {"csrf_token": csrf_token}


def require_role(*roles):
    if g.get("role") not in roles:
        abort(403)


def roles_required(*roles):
    def decorate(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            require_role(*roles)
            return view(*args, **kwargs)

        return wrapped
    return decorate


login_required = roles_required(*ROLES)


@admin.errorhandler(403)
def denied(error):
    return render_template("error.html", title="Acesso restrito",
                           message="Seu perfil não tem permissão para esta operação."), 403


@admin.route("/entrar", methods=["GET", "POST"])
def login():
    if g.get("role"):
        return redirect(url_for("admin.orders_dashboard" if g.staff_id else "admin.dashboard"))
    db = get_db()
    individual = has_staff(db)
    if not individual and current_app.config["LOCAL_ADMIN_ACCESS"]:
        if request.method == "POST":
            abort(405)
        return render_template("local_login.html")
    if request.method == "POST":
        username = request.form.get("login", "").strip().lower()[:41]
        employee = db.execute("SELECT * FROM staff WHERE login = ?", (username,)).fetchone() if individual else None
        # Mesmo custo de hash para logins desconhecidos e contas desativadas.
        credentials = employee or db.execute("SELECT password_hash FROM administrator WHERE id = 1").fetchone()
        password = request.form.get("password", "")
        if credentials and len(password) <= 128 and check_password_hash(credentials["password_hash"], password):
            with db:
                db.execute("BEGIN IMMEDIATE")
                valid = db.execute(
                    "SELECT 1 FROM staff WHERE id=? AND active=1 AND password_hash=?",
                    (employee["id"], employee["password_hash"]),
                ).fetchone() if employee else not individual and not has_staff(db)
                if valid:
                    start_session(db, employee)
                    return redirect(url_for("admin.orders_dashboard" if individual else "admin.dashboard"), code=303)
        with db:
            audit(db, "Entrada recusada")
        return render_template("login.html", individual=individual, error="Credenciais inválidas."), 401
    return render_template("login.html", individual=individual)


@admin.route("/acesso-local", methods=["GET", "POST"])
def local_login():
    if not current_app.config["LOCAL_ADMIN_ACCESS"]:
        abort(404)
    db = get_db()
    if has_staff(db):
        return redirect(url_for("admin.login"), code=303)
    if request.method == "GET":
        return render_template("local_login.html", use_ticket=True)
    with db:
        db.execute("BEGIN IMMEDIATE")
        if not consume_ticket(db, request.form.get("ticket", "")):
            audit(db, "Acesso local recusado")
            return render_template("local_login.html", error="O acesso venceu ou já foi usado."), 401
        start_session(db)
    return redirect(url_for("admin.dashboard"), code=303)


@admin.post("/sair")
@login_required
def logout():
    db = get_db()
    with db:
        end_session(db)
    return redirect(url_for("admin.login"), code=303)


@admin.route("/equipe", methods=["GET", "POST"])
@admin.route("/equipe/<int:employee_id>", methods=["GET", "POST"])
@roles_required("gerente")
def staff(employee_id=None):
    db = get_db()
    employees = db.execute("SELECT id, login, name, role, active FROM staff ORDER BY active DESC, name").fetchall()
    employee = next((row for row in employees if row["id"] == employee_id), None)
    if employee_id is not None and employee is None:
        abort(404)
    error = None
    if request.method == "POST":
        try:
            sign_again = save_staff(db, request.form, employee_id)
        except ValueError as invalid:
            error = str(invalid)
        except sqlite3.IntegrityError:
            error = "Este login já está em uso."
        else:
            if sign_again:
                session.clear()
                flash("Cadastro salvo. Entre com seu login e senha.")
                return redirect(url_for("admin.login"), code=303)
            flash("Cadastro salvo.")
            return redirect(url_for("admin.staff"), code=303)
    history = db.execute(
        """SELECT datetime(created_at, 'localtime') AS moment, actor, action, detail
           FROM admin_audit ORDER BY id DESC LIMIT 50"""
    ).fetchall()
    return render_template("staff.html", employee=employee, employees=employees, roles=ROLES,
                           history=history, error=error), 400 if error else 200


def search_key(value):
    return "".join(
        char for char in unicodedata.normalize("NFD", value.casefold())
        if not unicodedata.combining(char)
    )


def catalog_filters():
    return {
        key: request.args[key].strip()[:120]
        for key in ("q", "categoria", "estado") if request.args.get(key, "").strip()
    }


@admin.get("")
@roles_required("gerente")
def dashboard():
    db = get_db()
    categories = db.execute("SELECT * FROM categories ORDER BY id").fetchall()
    filters = catalog_filters()
    condition = {
        "publicado": "p.available = 1 AND c.visible = 1",
        "oculto": "p.available = 1 AND c.visible = 0",
        "indisponivel": "p.available = 0",
    }.get(filters.get("estado"), "1")
    category = filters.get("categoria")
    products = db.execute(
        f"""SELECT p.id, p.name, p.price_cents, p.price_from, p.available,
                   p.asset IS NOT NULL OR p.photo IS NOT NULL AS has_photo, c.name AS category,
                   c.visible AS category_visible
            FROM products p JOIN categories c ON c.id = p.category_id
            WHERE (? IS NULL OR c.id = ?) AND {condition}
            ORDER BY c.id, p.id""", (category, category),
    ).fetchall()
    if query := search_key(filters.get("q", "")):
        products = [p for p in products if query in search_key(p["name"])]
    return render_template("dashboard.html", categories=categories, products=products, filters=filters)


@admin.post("/produtos/<int:product_id>/disponibilidade")
@roles_required("gerente")
def set_availability(product_id):
    value = request.form.get("available")
    if value not in {"0", "1"}:
        abort(400)
    db = get_db()
    with db:
        changed = db.execute(
            """UPDATE products SET available = ?
               WHERE id = ? AND (? = 0 OR price_cents IS NOT NULL)""",
            (int(value), product_id, int(value)),
        )
        if not changed.rowcount:
            product = db.execute("SELECT id FROM products WHERE id = ?", (product_id,)).fetchone()
            if product is None:
                abort(404)
            flash("Informe um preço antes de disponibilizar o produto.", "error")
            return redirect(url_for("admin.edit_product", product_id=product_id), code=303)
        audit(db, "Disponibilidade", f"Produto {product_id} · {'ativo' if value == '1' else 'inativo'}")
    flash("Disponibilidade atualizada.")
    return redirect(url_for("admin.dashboard", _anchor="produtos", **catalog_filters()), code=303)


@admin.route("/categorias/nova", methods=["GET", "POST"])
@admin.route("/categorias/<int:category_id>", methods=["GET", "POST"])
@roles_required("gerente")
def edit_category(category_id=None):
    db = get_db()
    category = {"name": "", "visible": True}
    if category_id is not None:
        row = db.execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone()
        if row is None:
            abort(404)
        category = dict(row)

    error = None
    if request.method == "POST":
        category.update(name=request.form.get("name", "").strip(), visible="visible" in request.form)
        values = category["name"], category["visible"]
        if not 1 <= len(category["name"]) <= 80:
            error = "Informe um nome de categoria com até 80 caracteres."
        else:
            try:
                with db:
                    if category_id is None:
                        category_id = db.execute("INSERT INTO categories (name, visible) VALUES (?, ?)", values).lastrowid
                    else:
                        db.execute("UPDATE categories SET name = ?, visible = ? WHERE id = ?", (*values, category_id))
                    audit(db, "Categoria salva", f"{category_id} · {category['name']}")
            except sqlite3.IntegrityError:
                error = "Já existe uma categoria com esse nome."
            else:
                flash("Categoria salva.")
                return redirect(url_for("admin.dashboard"), code=303)
    return render_template("category.html", category=category, category_id=category_id, error=error), 400 if error else 200


def parse_price(value):
    if not value:
        return None
    match = PRICE_PATTERN.fullmatch(value)
    if not match:
        raise ValueError("Informe o preço sem separador de milhar, como 29,90.")
    whole, fraction = match.groups()
    return 100 * int(whole) + int((fraction or "").ljust(2, "0"))


def read_photo(upload):
    if upload.stream.seek(0, os.SEEK_END) > 8 * 1024 * 1024:
        raise ValueError("A foto deve ter até 8 MB.")
    upload.stream.seek(0)
    try:
        with Image.open(upload.stream, formats=["JPEG", "PNG", "WEBP"]) as source:
            if source.width * source.height > 24_000_000:
                raise ValueError("A foto deve ter até 24 megapixels.")
            photo = ImageOps.exif_transpose(source)
            photo.thumbnail((1600, 1600))
            has_alpha = "A" in photo.getbands() or "transparency" in photo.info
            output = io.BytesIO()
            photo.convert("RGBA" if has_alpha else "RGB").save(output, format="WEBP", quality=84)
            return output.getvalue()
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError("Envie uma foto válida em JPEG, PNG ou WebP.") from error


def edit_option_groups(db, product_id, options):
    if not options or options["replaces_base"]:
        return []
    existing = {
        row["group_name"]: (row["minimum"], row["maximum"])
        for row in db.execute(
            "SELECT group_name, minimum, maximum FROM order_option_rules WHERE product_id = ?", (product_id,)
        )
    }
    counts = Counter(item["grupo"] for item in options["items"])
    return [
        {"name": name, "count": count, "minimum": existing.get(name, ("", ""))[0],
         "maximum": existing.get(name, ("", ""))[1]}
        for name, count in counts.items()
    ]


def submitted_group_rules(groups, form, *, orderable):
    for index, group in enumerate(groups):
        group["minimum"] = form.get(f"group_min_{index}", "").strip()
        group["maximum"] = form.get(f"group_max_{index}", "").strip()
    valid_rules = []
    for group in groups:
        minimum, maximum = group["minimum"], group["maximum"]
        if not orderable and not minimum and not maximum:
            continue
        if not all(len(value) <= 4 and value.isascii() and value.isdecimal() for value in (minimum, maximum)):
            raise ValueError(f"Informe o mínimo e o máximo de escolhas em “{group['name']}”.")
        if not 0 <= int(minimum) <= int(maximum) <= group["count"]:
            raise ValueError(f"Confira os limites de escolhas em “{group['name']}”.")
        valid_rules.append((group["name"], int(minimum), int(maximum)))
    return valid_rules


@admin.route("/produtos/novo", methods=["GET", "POST"])
@admin.route("/produtos/<int:product_id>", methods=["GET", "POST"])
@roles_required("gerente")
def edit_product(product_id=None):
    db = get_db()
    categories = db.execute("SELECT id, name FROM categories ORDER BY id").fetchall()
    product = {
        "category_id": None, "name": "", "description": "", "price": "", "price_from": False,
        "available": False, "has_photo": False,
    }
    if product_id is not None:
        row = db.execute(
            """SELECT id, category_id, name, description, price_cents, price_from, available,
                      asset IS NOT NULL OR photo IS NOT NULL AS has_photo
               FROM products WHERE id = ?""", (product_id,)
        ).fetchone()
        if row is None:
            abort(404)
        product.update(dict(row))
        if row["price_cents"] is not None:
            whole, fraction = divmod(row["price_cents"], 100)
            product["price"] = f"{whole},{fraction:02d}"

    options = delivery_options(db, product_id=product_id).get(product_id) if product_id is not None else None
    groups = edit_option_groups(db, product_id, options)
    product["orderable"] = product_id is not None and db.execute(
        "SELECT 1 FROM order_products WHERE product_id = ?", (product_id,)
    ).fetchone() is not None
    error = None
    if request.method == "POST":
        form = request.form
        product["orderable"] = "orderable" in form
        if options:
            options["approved"] = "approve_options" in form
        category_id = next((item["id"] for item in categories if str(item["id"]) == form.get("category_id")), None)
        product.update(
            category_id=category_id,
            name=form.get("name", "").strip(),
            description=form.get("description", "").strip(),
            price=form.get("price", "").strip(),
            price_from="price_from" in form,
            available="available" in form,
        )
        try:
            rules = submitted_group_rules(groups, form, orderable=product["orderable"])
            if category_id is None:
                raise ValueError("Selecione uma categoria existente.")
            if not 1 <= len(product["name"]) <= 120 or len(product["description"]) > 1000:
                raise ValueError("Informe um nome de até 120 caracteres e uma descrição de até 1000.")
            price_cents = parse_price(product["price"])
            if price_cents is None and options and options["approved"] and options["replaces_base"]:
                totals = [item["preco_centavos"] for item in options["items"] if item["preco_centavos"] is not None]
                if totals:
                    price_cents = min(totals)
                    product["price_from"] = True
            if product["orderable"] and options and not options["approved"]:
                raise ValueError("Aprove as opções antes de habilitar pedidos para este produto.")
            if price_cents is None and (product["available"] or product["orderable"]):
                raise ValueError("Informe um preço antes de publicar o produto.")
            upload = request.files.get("photo")
            new_photo = read_photo(upload) if upload and upload.filename else None
        except ValueError as invalid:
            error = str(invalid)
        else:
            values = (
                category_id, product["name"], product["description"], price_cents,
                product["price_from"] and price_cents is not None, product["available"],
            )
            with db:
                if product_id is None:
                    product_id_saved = db.execute(
                        """INSERT INTO products
                           (category_id, name, description, price_cents, price_from, available, photo)
                           VALUES (?, ?, ?, ?, ?, ?, ?)""", (*values, new_photo),
                    ).lastrowid
                else:
                    product_id_saved = product_id
                    db.execute(
                        """UPDATE products SET category_id = ?, name = ?, description = ?,
                           price_cents = ?, price_from = ?, available = ? WHERE id = ?""",
                        (*values, product_id),
                    )
                    if options:
                        db.execute(
                            "UPDATE delivery_options SET approved = ? WHERE product_id = ?",
                            (options["approved"], product_id),
                        )
                    if new_photo is not None or "remove_photo" in form:
                        db.execute("UPDATE products SET asset = NULL, photo = ? WHERE id = ?", (new_photo, product_id))
                if groups:
                    db.execute("DELETE FROM order_option_rules WHERE product_id = ?", (product_id_saved,))
                    db.executemany(
                        "INSERT INTO order_option_rules VALUES (?, ?, ?, ?)",
                        [(product_id_saved, *rule) for rule in rules],
                    )
                if product["orderable"]:
                    db.execute("INSERT OR IGNORE INTO order_products VALUES (?)", (product_id_saved,))
                else:
                    db.execute("DELETE FROM order_products WHERE product_id = ?", (product_id_saved,))
                audit(db, "Produto salvo", f"{product_id_saved} · {product['name']} · {price_cents} centavos"
                      if price_cents is not None else f"{product_id_saved} · {product['name']} · sem preço")
            flash("Produto salvo.")
            return redirect(url_for("admin.dashboard"), code=303)
    return render_template(
        "product.html", product=product, product_id=product_id, categories=categories, options=options, groups=groups, error=error
    ), 400 if error else 200


@admin.route("/produtos/<int:product_id>/opcoes", methods=["GET", "POST"])
@roles_required("gerente")
def edit_options(product_id):
    db = get_db()
    error = None
    with db:
        if request.method == "POST":
            db.execute("BEGIN IMMEDIATE")
        product = db.execute("SELECT id,name FROM products WHERE id=?", (product_id,)).fetchone()
        if not product:
            abort(404)
        options = delivery_options(db, product_id=product_id).get(product_id, {})
        items = options.get("items", [])
        variants = options.get("replaces_base", False)
        revision = hashlib.sha256(json.dumps(options, sort_keys=True).encode()).hexdigest()
        if request.method == "POST":
            index = request.form.get("index", type=int)
            if request.form.get("revision") != revision or index is None or not 0 <= index <= len(items):
                abort(409, "Opções alteradas. Atualize a página.")
            action = request.form.get("action")
            if action == "remove" and index < len(items):
                items.pop(index)
            elif action == "save":
                name = request.form.get("name", "").strip()
                group = request.form.get("group", "").strip()
                if not items:
                    variants = request.form.get("mode") == "variant"
                try:
                    price = parse_price(request.form.get("price", "").strip())
                    if price is None or not 1 <= len(group) <= 100 or not 1 <= len(name) <= 120:
                        raise ValueError("Confira grupo, nome e preço. Use zero somente para uma opção incluída.")
                    if any(i != index and (x["grupo"].casefold(), x["nome"].casefold()) ==
                           (group.casefold(), name.casefold()) for i, x in enumerate(items)):
                        raise ValueError("Essa opção já existe no grupo.")
                    items[index:index + 1] = [dict(grupo=group, nome=name, preco_centavos=price)]
                except ValueError as exc:
                    error = str(exc)
            else:
                abort(400)
            if not error:
                db.execute("""CREATE TABLE IF NOT EXISTS delivery_options (
                    product_id INTEGER PRIMARY KEY REFERENCES products(id) ON DELETE CASCADE,
                    options_json TEXT NOT NULL, replaces_base INTEGER NOT NULL CHECK(replaces_base IN (0,1)),
                    approved INTEGER NOT NULL DEFAULT 0 CHECK(approved IN (0,1)))""")
                if items:
                    db.execute("""INSERT INTO delivery_options(product_id, options_json, replaces_base, approved)
                        VALUES(?,?,?,0) ON CONFLICT(product_id) DO UPDATE SET
                        options_json=excluded.options_json, replaces_base=excluded.replaces_base, approved=0""",
                        (product_id, json.dumps(items, ensure_ascii=False), variants))
                else:
                    db.execute("DELETE FROM delivery_options WHERE product_id=?", (product_id,))
                db.execute("DELETE FROM order_products WHERE product_id=?", (product_id,))
                audit(db, "Opções alteradas", f"Produto {product_id}, {action} {index}")
                flash("Confira as opções e habilite os pedidos no cadastro do produto.")
                return redirect(request.path, code=303)
    return render_template("options.html", product=product, items=items, variants=variants,
                           revision=revision, error=error), 400 if error else 200


@admin.get("/produtos/<int:product_id>/foto")
@login_required
def photo(product_id):
    return product_photo(product_id, public=False)


@admin.get("/qr.png")
@roles_required("gerente")
def qr():
    address = current_app.config["MENU_URL"]
    if not address:
        abort(404)
    image = qrcode.make(address, box_size=10, border=4)
    output = io.BytesIO()
    image.save(output, format="PNG")
    output.seek(0)
    return send_file(output, mimetype="image/png", download_name="temakeria-cardapio.png")


@admin.app_errorhandler(413)
def photo_too_large(error):
    return render_template(
        "error.html", title="Envio muito grande", message="Volte ao formulário e escolha uma foto de até 8 MB."
    ), 413
