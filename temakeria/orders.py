"""Fluxo do cliente e gravação transacional das comandas."""

from collections import Counter
import hmac
import json
import re
import secrets
from contextlib import closing

from flask import Blueprint, abort, current_app, jsonify, render_template, request, session

from .db import connect, delivery_options, get_db

TABLE_PREFIX = "/mesa"
customer_orders = Blueprint("customer_orders", __name__, url_prefix=TABLE_PREFIX)
KEY_PATTERN = re.compile(r"[A-Za-z0-9_-]{32}")


def order_products(db, *, include_disabled=False):
    options = delivery_options(db, approved_only=False)
    limits = {}
    for rule in db.execute("SELECT product_id, group_name, minimum, maximum FROM order_option_rules"):
        limits.setdefault(rule["product_id"], {})[rule["group_name"]] = (rule["minimum"], rule["maximum"])
    result = {}
    for row in db.execute(
        """SELECT p.id, p.name, p.price_cents, p.price_from, c.name AS category
           FROM products p LEFT JOIN order_products op ON p.id = op.product_id
           JOIN categories c ON c.id = p.category_id
           WHERE c.visible = 1 AND p.price_cents IS NOT NULL
             AND (? OR (p.available = 1 AND op.product_id IS NOT NULL))
           ORDER BY c.id, p.id""", (include_disabled,)
    ):
        choices = options.get(row["id"])
        if choices and not choices["approved"]:
            continue
        # Products with a starting price require an approved list of final prices.
        if row["price_from"] and not (choices and choices["replaces_base"]):
            continue
        items = []
        if choices:
            for index, item in enumerate(choices["items"]):
                price = item["preco_centavos"]
                if choices["replaces_base"] and price is None:
                    continue
                items.append(dict(item, index=index, cents=price if price is not None else 0))
        variants = bool(choices and choices["replaces_base"])
        if include_disabled and not variants and any(item["preco_centavos"] is None for item in items):
            continue
        if variants and not items:
            continue
        rules = limits.get(row["id"], {}) if not variants else {}
        if not variants:
            counts = Counter(item["grupo"] for item in items)
            if any(group not in rules or rules[group][1] > count for group, count in counts.items()):
                continue
            rules = {group: rules[group] for group in counts}
        result[row["id"]] = dict(row, choices=items, variants=variants, rules=rules)
    return result


def table_for_token(db, token):
    if not KEY_PATTERN.fullmatch(token):
        abort(404)
    table = db.execute(
        "SELECT id, number FROM dining_tables WHERE token = ? AND active = 1", (token,)
    ).fetchone()
    if table is None:
        abort(404)
    return table


@customer_orders.get("/<token>")
def menu_for_table(token):
    if not current_app.secret_key:
        abort(404)
    db = get_db()
    db.execute("BEGIN")
    table = table_for_token(db, token)
    if "order_csrf" not in session:
        session["order_csrf"] = secrets.token_urlsafe(24)
    return render_template(
        "order.html", table=table, token=token, products=order_products(db).values(),
        csrf=session["order_csrf"], request_key=secrets.token_urlsafe(24),
    )


def calculate_order(products, lines):
    if not isinstance(lines, list) or not 1 <= len(lines) <= 30:
        raise ValueError("Inclua de 1 a 30 itens no pedido.")
    items = []
    for line in lines:
        if not isinstance(line, dict):
            raise ValueError("Item inválido.")
        product_id = line.get("product")
        quantity = line.get("quantity")
        indices = line.get("choices")
        displayed_price = line.get("price")
        if (type(product_id) is not int or product_id not in products or
                type(quantity) is not int or not 1 <= quantity <= 30 or
                not isinstance(indices, list) or any(type(index) is not int for index in indices) or
                len(set(indices)) != len(indices) or type(displayed_price) is not int):
            raise ValueError("Item indisponível ou quantidade inválida. Confira o cardápio.")
        product = products[product_id]
        available = {option["index"]: option for option in product["choices"]}
        if any(index not in available for index in indices) or (product["variants"] and len(indices) != 1):
            raise ValueError("Escolha as opções válidas para o produto.")
        selected = [available[index] for index in indices]
        counts = Counter(option["grupo"] for option in selected)
        for group, (minimum, maximum) in product["rules"].items():
            if not minimum <= counts[group] <= maximum:
                raise ValueError(f"{group} Selecione de {minimum} a {maximum} opções para {product['name']}.")
        cents = 0 if product["variants"] else product["price_cents"]
        cents += sum(option["cents"] for option in selected)
        if cents != displayed_price:
            raise ValueError("O preço mudou. Reabra o cardápio e confira o pedido.")
        items.append({
            "name": product["name"], "quantity": quantity, "price_cents": cents,
            "options": [" – ".join((option["grupo"], option["nome"])) for option in selected],
        })
    return items, sum(item["price_cents"] * item["quantity"] for item in items)


@customer_orders.post("/<token>/pedidos")
def create_order(token):
    if not current_app.secret_key:
        abort(404)
    key = request.headers.get("X-Order-Token", "")
    expected = session.get("order_csrf", "")
    if not expected or not hmac.compare_digest(expected.encode(), key.encode()):
        abort(400)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400)
    request_key, notes = data.get("key"), data.get("notes", "")
    if (not isinstance(request_key, str) or not KEY_PATTERN.fullmatch(request_key) or
            not isinstance(notes, str) or len(notes) > 200):
        abort(400)
    notes = " ".join(notes.split())
    # The public catalog connection stays read-only. Only this route opens a writer.
    with closing(connect(current_app.config["DATABASE"])) as db, db:
        db.execute("BEGIN IMMEDIATE")
        table = table_for_token(db, token)
        previous = db.execute(
            "SELECT id FROM table_orders WHERE table_id = ? AND request_key = ?",
            (table["id"], request_key),
        ).fetchone()
        if previous:
            return jsonify(number=previous["id"])
        try:
            items, total = calculate_order(order_products(db), data.get("items"))
        except ValueError as error:
            return jsonify(error=str(error)), 409
        order = db.execute(
            """INSERT INTO table_orders (table_id, request_key, items_json, notes, total_cents)
               VALUES (?, ?, ?, ?, ?)""",
            (table["id"], request_key, json.dumps(items, ensure_ascii=False), notes, total),
        )
        return jsonify(number=order.lastrowid), 201
