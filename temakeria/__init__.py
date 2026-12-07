import io
from collections import OrderedDict, deque
from datetime import timedelta
from ipaddress import ip_address
from pathlib import Path
from threading import Lock
from time import monotonic

from flask import Flask, abort, jsonify, redirect, render_template, request, send_file, send_from_directory, url_for

from .db import close_db, delivery_options, get_db

ROOT = Path(__file__).resolve().parent.parent


class RequestLimits:
    """Janela móvel em memória para o processo Waitress do computador central."""

    def __init__(self):
        self.buckets = OrderedDict()
        self.lock = Lock()

    def exceeded(self, key, limit):
        with self.lock:
            now = monotonic()
            attempts = self.buckets.setdefault(key, deque())
            self.buckets.move_to_end(key)
            if len(self.buckets) > 4096:
                self.buckets.popitem(last=False)
            while attempts and attempts[0] <= now - 60:
                attempts.popleft()
            if len(attempts) >= limit:
                return True
            attempts.append(now)
            return False


def create_app(database, *, admin_key=None, menu_url=None, order_key=None, local_access=False):
    app = Flask(__name__)
    app.config.update(DATABASE=database, DATABASE_READONLY=admin_key is None, MENU_URL=menu_url)
    app.teardown_appcontext(close_db)
    app.jinja_env.filters["brl"] = format_brl
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
    limits = RequestLimits()

    @app.before_request
    def restrict_access():
        remote = request.remote_addr
        if admin_key is not None:
            try:
                local = ip_address(remote).is_loopback
            except ValueError:
                local = False
            if not local:
                abort(403)
            if request.method == "POST" and request.endpoint in {"admin.login", "admin.local_login"}:
                if limits.exceeded(("login",), 12):
                    return render_template("error.html", title="Muitas tentativas",
                                           message="Aguarde um minuto antes de entrar novamente."), 429, {"Retry-After": "60"}
        elif request.blueprint == "customer_orders":
            token = request.view_args["token"][:40]
            if request.method == "POST":
                limit = 15 if request.endpoint == "customer_orders.activate" else 40
                blocked = (limits.exceeded(("post", remote), 180)
                           or limits.exceeded((request.endpoint, token), limit))
            else:
                blocked = limits.exceeded(("read", remote), 1200)
            if blocked:
                return jsonify(error="Muitas tentativas. Aguarde um minuto e tente de novo."), 429, {"Retry-After": "60"}

    @app.after_request
    def response_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
        )
        if admin_key is not None:
            response.headers["Cache-Control"] = "no-store"
        elif response.mimetype == "text/html":
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/assets/<path:filename>")
    def asset(filename):
        if not filename.endswith(".webp"):
            abort(404)
        return send_from_directory(ROOT / "assets", filename, mimetype="image/webp")

    if admin_key is not None:
        from .admin import admin
        from . import operations, order_admin
        from .staff import SESSION_SECONDS

        app.config.update(
            SECRET_KEY=admin_key,
            LOCAL_ADMIN_ACCESS=local_access,
            TRUSTED_HOSTS=["127.0.0.1", "localhost"],
            SESSION_COOKIE_NAME="temakeria_admin",
            SESSION_COOKIE_SAMESITE="Strict",
            PERMANENT_SESSION_LIFETIME=timedelta(seconds=SESSION_SECONDS),
            MAX_CONTENT_LENGTH=9 * 1024 * 1024,
            MAX_FORM_MEMORY_SIZE=128 * 1024,
            MAX_FORM_PARTS=128,
        )
        app.register_blueprint(admin)
        app.add_url_rule("/", endpoint="start", view_func=lambda: redirect(url_for("admin.login")))
        return app

    from .orders import customer_orders

    app.config.update(SECRET_KEY=order_key, SESSION_COOKIE_NAME="temakeria_pedido", SESSION_COOKIE_SAMESITE="Lax")
    app.register_blueprint(customer_orders)

    @app.get("/")
    def start():
        return redirect(url_for("menu"))

    @app.get("/cardapio")
    def menu():
        db = get_db()
        db.execute("BEGIN")
        options = delivery_options(db)
        products = db.execute(
            """SELECT p.id, p.name, p.description, p.price_cents, p.price_from,
                      p.asset IS NOT NULL OR p.photo IS NOT NULL AS has_photo,
                      c.id AS category_id, c.name AS category_name
               FROM products p JOIN categories c ON c.id = p.category_id
               WHERE p.available = 1 AND c.visible = 1
               ORDER BY c.id, p.id"""
        )
        categories = {}
        for product in products:
            category = categories.setdefault(
                product["category_id"], {"name": product["category_name"], "products": []}
            )
            category["products"].append(dict(product, options=options.get(product["id"])))
        return render_template("menu.html", categories=categories)

    @app.get("/cardapio/fotos/<int:product_id>")
    def menu_photo(product_id):
        return product_photo(product_id, public=True)

    return app


def product_photo(product_id, *, public):
    query = """SELECT p.asset, p.photo FROM products p
               JOIN categories c ON c.id = p.category_id WHERE p.id = ?"""
    if public:
        query += " AND p.available = 1 AND c.visible = 1"
    product = get_db().execute(query, (product_id,)).fetchone()
    if not product:
        abort(404)
    if product["photo"] is not None:
        response = send_file(io.BytesIO(product["photo"]), mimetype="image/webp")
    elif product["asset"]:
        response = send_from_directory(ROOT / "assets", product["asset"], mimetype="image/webp", max_age=0)
    else:
        abort(404)
    response.headers["Cache-Control"] = "no-cache"
    return response


def format_brl(cents):
    whole, fraction = divmod(cents, 100)
    return f"R$ {whole:,}".replace(",", ".") + f",{fraction:02d}"
