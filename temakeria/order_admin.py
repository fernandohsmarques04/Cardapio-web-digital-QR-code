"""Controle do salão no painel autenticado do restaurante."""

import io
import json
import secrets
from functools import wraps
from urllib.parse import urljoin
from zipfile import ZipFile

import qrcode
from flask import abort, current_app, flash, g, redirect, render_template, request, send_file, url_for

from .admin import admin, login_required, require_role, roles_required
from .db import get_db
from .orders import TABLE_PREFIX, order_products
from .printing import configured_printer
from .service import (
    NEXT_STATUS, PAYMENT_METHODS, bill, change_status, current_service, get_service, money,
    open_table, order_history, record, save_order, settle,
)


def transaction(view):
    @wraps(view)
    def execute(**kwargs):
        db = get_db()
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                return view(db, **kwargs)
        except ValueError as exc:
            return render_template("error.html", title="Confira os dados", message=str(exc)), 409
    return execute


def dashboard_redirect():
    return redirect(url_for("admin.orders_dashboard"), code=303)


def service_redirect(service_id):
    return redirect(url_for("admin.service_detail", service_id=service_id), code=303)


@admin.get("/pedidos")
@login_required
def orders_dashboard():
    db = get_db()
    db.execute("BEGIN")
    tables = db.execute("""SELECT t.id, t.number, s.id AS session_id,
        COALESCE(sum(CASE WHEN o.status <> 'Cancelado' THEN o.total_cents END),0) AS total_cents
        FROM dining_tables t LEFT JOIN service_sessions s ON s.table_id = t.id AND s.closed_at IS NULL
        LEFT JOIN table_orders o ON o.session_id = s.id
        WHERE t.active = 1 GROUP BY t.id ORDER BY t.number""").fetchall()
    orders = [dict(row, items=json.loads(row["items_json"])) for row in db.execute(
        """SELECT o.*, COALESCE(s.table_number, t.number) AS table_number, s.closed_at
           FROM table_orders o JOIN dining_tables t ON t.id = o.table_id
           LEFT JOIN service_sessions s ON s.id = o.session_id
           WHERE (o.session_id IS NOT NULL AND s.closed_at IS NULL)
              OR o.id IN (SELECT id FROM table_orders ORDER BY id DESC LIMIT 50)
              OR (o.print_state <> 'sent' AND o.status <> 'Cancelado')
           ORDER BY o.id DESC""")]
    return render_template("orders_admin.html", tables=tables, orders=orders, printer=configured_printer(),
                           next_status=NEXT_STATUS)


@admin.post("/pedidos/liberar-produtos")
@roles_required("gerente")
@transaction
def enable_order_products(db):
    ids = [(pid,) for pid in order_products(db, include_disabled=True)]
    db.executemany("UPDATE products SET available = 1 WHERE id = ?", ids)
    db.executemany("INSERT OR IGNORE INTO order_products VALUES (?)", ids)
    record(db, g.actor, "Liberação de produtos", detail=str(len(ids)))
    flash(f"{len(ids)} produtos aptos estão disponíveis para pedidos.")
    return dashboard_redirect()


@admin.get("/mesas")
@roles_required("gerente")
def dining_tables():
    tables = get_db().execute("""SELECT t.*, s.id AS session_id FROM dining_tables t
        LEFT JOIN service_sessions s ON s.table_id = t.id AND s.closed_at IS NULL ORDER BY number""").fetchall()
    return render_template("tables_admin.html", tables=tables, menu_url=current_app.config["MENU_URL"])


def table_number():
    number = request.form.get("number", type=int)
    if number is None or not 1 <= number <= 999:
        abort(400)
    return number


def tables_redirect():
    return redirect(url_for("admin.dining_tables"), code=303)


@admin.post("/mesas")
@roles_required("gerente")
@transaction
def add_dining_table(db):
    number = table_number()
    added = db.execute("INSERT INTO dining_tables (number, token) VALUES (?, ?) ON CONFLICT(number) DO NOTHING",
                       (number, secrets.token_urlsafe(24)))
    if added.rowcount:
        record(db, g.actor, "Cadastro", table_id=added.lastrowid, detail=str(number))
    else:
        flash("Este número de mesa já existe.", "error")
    return tables_redirect()


@admin.post("/mesas/<int:table_id>/editar")
@roles_required("gerente")
@transaction
def edit_dining_table(db, table_id):
    number = table_number()
    if current_service(db, table_id):
        raise ValueError("Encerre o atendimento antes de alterar a mesa.")
    if db.execute("SELECT id FROM dining_tables WHERE number = ? AND id <> ?", (number, table_id)).fetchone():
        raise ValueError("Este número de mesa já existe.")
    old = db.execute("SELECT number FROM dining_tables WHERE id = ?", (table_id,)).fetchone()
    if not old:
        abort(404)
    db.execute("UPDATE dining_tables SET number = ? WHERE id = ?", (number, table_id))
    record(db, g.actor, "Renumeração", table_id=table_id, detail=f"{old['number']} → {number}")
    return tables_redirect()


@admin.post("/mesas/<int:table_id>/ativar")
@roles_required("gerente")
@transaction
def toggle_dining_table(db, table_id):
    if current_service(db, table_id):
        raise ValueError("Encerre o atendimento antes de pausar a mesa.")
    if not db.execute("UPDATE dining_tables SET active = 1 - active WHERE id = ?", (table_id,)).rowcount:
        abort(404)
    active = db.execute("SELECT active FROM dining_tables WHERE id = ?", (table_id,)).fetchone()[0]
    record(db, g.actor, "Ativação" if active else "Pausa", table_id=table_id)
    return tables_redirect()


def qr_png(table):
    if not current_app.config["MENU_URL"]:
        abort(404)
    url = urljoin(current_app.config["MENU_URL"], f"{TABLE_PREFIX}/{table['token']}")
    output = io.BytesIO()
    qrcode.make(url).save(output, format="PNG")
    output.seek(0)
    return output


@admin.get("/mesas/<int:table_id>/qr.png")
@roles_required("gerente")
def table_qr(table_id):
    table = get_db().execute("SELECT * FROM dining_tables WHERE id = ? AND active = 1", (table_id,)).fetchone()
    if table is None:
        abort(404)
    return send_file(qr_png(table), mimetype="image/png", download_name=f"mesa-{table['number']:02d}.png")


@admin.get("/mesas/qr.zip")
@roles_required("gerente")
def tables_zip():
    output = io.BytesIO()
    with ZipFile(output, "w") as archive:
        for table in get_db().execute("SELECT * FROM dining_tables WHERE active = 1 ORDER BY number"):
            archive.writestr(f"mesa-{table['number']:02d}.png", qr_png(table).read())
    output.seek(0)
    return send_file(output, mimetype="application/zip", as_attachment=True, download_name="mesas.zip")


@admin.post("/mesas/<int:table_id>/abrir")
@login_required
@transaction
def open_service(db, table_id):
    return service_redirect(open_table(db, table_id, g.actor))


@admin.get("/atendimentos/<int:service_id>")
@login_required
def service_detail(service_id):
    db = get_db()
    db.execute("BEGIN")
    service = db.execute("SELECT * FROM service_sessions WHERE id = ?", (service_id,)).fetchone()
    if not service:
        abort(404)
    if service["closed_at"]:
        require_role("gerente", "caixa")
    return render_template(
        "service_detail.html", service=service, orders=order_history(db, service_id),
        products=list(order_products(db).values()) if not service["closed_at"] else [],
        subtotal=bill(db, service_id), methods=PAYMENT_METHODS, key=secrets.token_urlsafe(24),
        next_status=NEXT_STATUS,
        payments=db.execute("SELECT * FROM payments WHERE session_id = ?", (service_id,)).fetchall(),
        events=db.execute("SELECT * FROM service_events WHERE session_id = ? ORDER BY id DESC", (service_id,)),
    )


@admin.get("/atendimentos")
@roles_required("gerente", "caixa")
def service_history():
    page = max(1, min(10000000, request.args.get("pagina", 1, type=int)))
    table = request.args.get("mesa", type=int)
    rows = get_db().execute("""SELECT * FROM service_sessions WHERE (? IS NULL OR table_number = ?)
        ORDER BY id DESC LIMIT 51 OFFSET ?""", (table, table, (page - 1) * 50)).fetchall()
    return render_template("service_history.html", services=rows[:50], more=len(rows) > 50, page=page, table=table)


@admin.post("/atendimentos/<int:service_id>/pedido")
@login_required
@transaction
def manual_order(db, service_id):
    service = get_service(db, service_id, active=True)
    try:
        lines = json.loads(request.form.get("items", ""))
    except (ValueError, RecursionError):
        raise ValueError("Pedido manual inválido.") from None
    number, created = save_order(db, service, dict(key=request.form.get("key"), items=lines,
                                notes=request.form.get("notes", "")), g.actor, "Manual")
    flash(f"Pedido {number} registrado." if created else f"O pedido {number} já foi registrado.")
    return service_redirect(service_id)


@admin.post("/pedidos/<int:order_id>/status")
@login_required
@transaction
def change_order_status(db, order_id):
    status = request.form.get("status", "")
    if status == "Cancelado":
        require_role("gerente")
    sid = change_status(db, order_id, status, request.form.get("reason", ""), g.actor)
    if status == "Cancelado":
        flash("Pedido cancelado. Avise a cozinha se a comanda já saiu.", "error")
    return service_redirect(sid) if request.form.get("detail") else dashboard_redirect()


@admin.post("/atendimentos/<int:service_id>/fechar")
@roles_required("gerente", "caixa")
@transaction
def close_service(db, service_id):
    if money(request.form.get("discount", "")):
        require_role("gerente")
    settle(db, service_id, request.form, g.actor)
    flash("Conta encerrada e mesa liberada.")
    return dashboard_redirect()


@admin.post("/pedidos/<int:order_id>/imprimir")
@login_required
@transaction
def requeue_order(db, order_id):
    changed = db.execute("""UPDATE table_orders SET print_state = 'pending'
        WHERE id = ? AND print_state IN ('review', 'sent') AND status <> 'Cancelado'""", (order_id,))
    if changed.rowcount:
        row = db.execute("SELECT * FROM table_orders WHERE id = ?", (order_id,)).fetchone()
        record(db, g.actor, "Reimpressão", order_id=order_id, table_id=row["table_id"], session_id=row["session_id"])
        flash("Comanda enviada para nova tentativa de impressão.")
    else:
        flash("Verifique a fila. A comanda não foi reenviada.", "error")
    return dashboard_redirect()
