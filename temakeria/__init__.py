import io
from pathlib import Path

from flask import Flask, abort, redirect, render_template, send_file, send_from_directory, url_for

from .db import close_db, delivery_options, get_db

ROOT = Path(__file__).resolve().parent.parent


def create_app(database, *, admin_key=None, menu_url=None, order_key=None, local_access=False):
    app = Flask(__name__)
    app.config.update(DATABASE=database, DATABASE_READONLY=admin_key is None, MENU_URL=menu_url)
    app.teardown_appcontext(close_db)
    app.jinja_env.filters["brl"] = format_brl
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024

    @app.after_request
    def response_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        if admin_key is not None:
            response.headers["Cache-Control"] = "no-store"
            response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; form-action 'self'"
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
        from . import order_admin

        app.config.update(
            SECRET_KEY=admin_key,
            LOCAL_ADMIN_ACCESS=local_access,
            TRUSTED_HOSTS=["127.0.0.1", "localhost"],
            SESSION_COOKIE_NAME="temakeria_admin",
            SESSION_COOKIE_SAMESITE="Strict",
            MAX_CONTENT_LENGTH=9 * 1024 * 1024,
            MAX_FORM_MEMORY_SIZE=128 * 1024,
            MAX_FORM_PARTS=20,
        )
        app.register_blueprint(admin)
        app.add_url_rule("/", endpoint="start", view_func=lambda: redirect(url_for("admin.dashboard")))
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
