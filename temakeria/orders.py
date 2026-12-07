"""Fluxo do cliente e gravação transacional das comandas."""

from collections import Counter
import hmac
from ipaddress import ip_address
import re
import secrets
from contextlib import closing

from flask import Blueprint, abort, current_app, jsonify, render_template, request, session

from .db import connect, delivery_options, get_db
from .service import clean_note, current_service, order_history, save_order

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
        """SELECT p.id, p.name, p.price_cents, p.price_from, c.name AS category,
                  c.id AS category_id, p.description, p.asset IS NOT NULL OR p.photo IS NOT NULL AS has_photo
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
    service = current_service(db, table["id"])
    return render_template(
        "order.html", table=table, token=token, products=order_products(db).values(),
        session_id=service["id"] if authorized(service) else None,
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
            "product_id": product_id, "notes": clean_note(line.get("notes", "")),
            "name": product["name"], "quantity": quantity, "price_cents": cents,
            "options": [" – ".join((option["grupo"], option["nome"])) for option in selected],
        })
    return items, sum(item["price_cents"] * item["quantity"] for item in items)


@customer_orders.after_request
def private_response(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def authorized(service):
    return service is not None and session.get("service_id") == service["id"]


def posted_data():
    if not current_app.secret_key:
        abort(404)
    key = request.headers.get("X-Order-Token", "")
    expected = session.get("order_csrf", "")
    if not expected or not hmac.compare_digest(expected.encode(), key.encode()):
        abort(400)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400)
    return data


@customer_orders.post("/<token>/ativar")
def activate(token):
    posted_data()
    peer = ip_address(request.remote_addr)
    if not (peer.is_private or peer.is_loopback) or any(
        key in request.headers for key in ("Forwarded", "X-Forwarded-For", "X-Real-IP")
    ):
        return jsonify(error="Conecte-se ao Wi-Fi do restaurante para entrar na mesa."), 403
    db = get_db()
    db.execute("BEGIN")
    service = current_service(db, table_for_token(db, token)["id"])
    if not service:
        return jsonify(error="Peça à equipe para abrir o atendimento desta mesa."), 409
    session["service_id"] = service["id"]
    return jsonify(session_id=service["id"])


@customer_orders.get("/<token>/conta")
def account(token):
    if not current_app.secret_key:
        abort(404)
    db = get_db()
    db.execute("BEGIN")
    service = current_service(db, table_for_token(db, token)["id"])
    if not authorized(service):
        return jsonify(session_id=None, authorized=False, open=bool(service), orders=[], total_cents=0)
    orders = [
        dict(number=row["id"], status=row["status"], total_cents=row["total_cents"],
             items=row["items"], notes=row["notes"], created_at=row["created_at"])
        for row in order_history(db, service["id"])
    ]
    total = sum(order["total_cents"] for order in orders if order["status"] != "Cancelado")
    return jsonify(session_id=service["id"], authorized=True, open=True, orders=orders, total_cents=total)


@customer_orders.post("/<token>/pedidos")
def create_order(token):
    data = posted_data()
    with closing(connect(current_app.config["DATABASE"])) as db, db:
        db.execute("BEGIN IMMEDIATE")
        table = table_for_token(db, token)
        service = current_service(db, table["id"])
        if not authorized(service) or type(data.get("session_id")) is not int or data["session_id"] != service["id"]:
            return jsonify(error="Atendimento inválido ou encerrado. Confirme com a equipe.", expired=True), 409
        try:
            number, created = save_order(db, service, data, "cliente", "QR")
        except ValueError as error:
            return jsonify(error=str(error)), 409
        return jsonify(number=number), 201 if created else 200
