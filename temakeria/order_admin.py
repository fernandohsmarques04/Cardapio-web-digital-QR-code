"""Mesas, QR codes e comandas no painel administrativo local."""

import io
import json
import secrets
from urllib.parse import urljoin

import qrcode
from flask import abort, current_app, flash, redirect, render_template, request, send_file, url_for

from .admin import admin, login_required
from .db import get_db
from .printing import configured_printer
from .orders import TABLE_PREFIX, order_products


@admin.get("/pedidos")
@login_required
def orders_dashboard():
    db = get_db()
    orders = [
        dict(row, items=json.loads(row["items_json"]))
        for row in db.execute(
            """SELECT o.*, t.number AS table_number
               FROM table_orders o JOIN dining_tables t ON t.id = o.table_id
               WHERE o.print_state <> 'sent' OR o.id IN (
                   SELECT id FROM table_orders WHERE print_state = 'sent' ORDER BY id DESC LIMIT 100
               )
               ORDER BY o.print_state = 'sent', o.id DESC"""
        )
    ]
    return render_template("orders_admin.html", orders=orders, printer=configured_printer())


@admin.post("/pedidos/liberar-produtos")
@login_required
def enable_order_products():
    db = get_db()
    with db:
        db.execute("BEGIN IMMEDIATE")
        products = order_products(db, include_disabled=True)
        ids = [(product_id,) for product_id in products]
        db.executemany("UPDATE products SET available = 1 WHERE id = ?", ids)
        db.executemany("INSERT OR IGNORE INTO order_products VALUES (?)", ids)
    flash(f"{len(ids)} produtos aptos estão disponíveis para pedidos.")
    return redirect(url_for("admin.orders_dashboard"), code=303)


@admin.get("/mesas")
@login_required
def dining_tables():
    tables = get_db().execute("SELECT * FROM dining_tables ORDER BY number").fetchall()
    return render_template("tables_admin.html", tables=tables, menu_url=current_app.config["MENU_URL"])


@admin.post("/mesas")
@login_required
def add_dining_table():
    number = request.form.get("number", type=int)
    if number is None or not 1 <= number <= 999:
        abort(400)
    db = get_db()
    with db:
        db.execute(
            "INSERT INTO dining_tables (number, token) VALUES (?, ?) ON CONFLICT(number) DO NOTHING",
            (number, secrets.token_urlsafe(24)),
        )
    return redirect(url_for("admin.dining_tables"), code=303)


@admin.post("/mesas/<int:table_id>/ativar")
@login_required
def toggle_dining_table(table_id):
    db = get_db()
    with db:
        changed = db.execute("UPDATE dining_tables SET active = 1 - active WHERE id = ?", (table_id,))
        if not changed.rowcount:
            abort(404)
    return redirect(url_for("admin.dining_tables"), code=303)


@admin.get("/mesas/<int:table_id>/qr.png")
@login_required
def table_qr(table_id):
    menu_url = current_app.config["MENU_URL"]
    table = get_db().execute(
        "SELECT token FROM dining_tables WHERE id = ? AND active = 1", (table_id,)
    ).fetchone()
    if not menu_url or table is None:
        abort(404)
    url = urljoin(menu_url, f"{TABLE_PREFIX}/{table['token']}")
    output = io.BytesIO()
    qrcode.make(url).save(output, format="PNG")
    output.seek(0)
    return send_file(output, mimetype="image/png", download_name=f"mesa-{table_id}.png")


@admin.post("/pedidos/<int:order_id>/imprimir")
@login_required
def requeue_order(order_id):
    db = get_db()
    with db:
        changed = db.execute(
            """UPDATE table_orders SET print_state = 'pending'
               WHERE id = ? AND print_state IN ('review', 'sent')""",
            (order_id,),
        )
    if changed.rowcount:
        flash("Comanda enviada para nova tentativa de impressão.")
    return redirect(url_for("admin.orders_dashboard"), code=303)
