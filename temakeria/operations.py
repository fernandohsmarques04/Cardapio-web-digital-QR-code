"""Relatórios de vendas liquidadas e operação do computador central."""

import argparse
from collections import Counter
from datetime import date, timedelta
import json
from pathlib import Path
import sqlite3
import subprocess

from flask import abort, current_app, flash, redirect, render_template, request, url_for

from . import ROOT
from .admin import admin, login_required, roles_required
from .configurar_pedidos import detect_windows_devices, write_setting
from .db import backup_database, get_db
from .printing import configured_printer
from .staff import audit


def sales_summary(db, first, last):
    # Datas de negócio no fuso do computador central, timestamps persistidos em UTC.
    dates = (first.isoformat(), last.isoformat())
    sales = db.execute("""
        SELECT *, date(closed_at,'localtime') AS day FROM service_sessions
        WHERE subtotal_cents > 0 AND date(closed_at,'localtime') BETWEEN ? AND ?
        ORDER BY closed_at DESC, id DESC""", dates).fetchall()
    daily, tables, products, methods = Counter(), Counter(), Counter(), Counter()
    for sale in sales:
        daily[sale["day"]] += sale["total_cents"]
        tables[sale["table_number"]] += 1
    count = 0
    for row in db.execute("""
        SELECT items_json FROM table_orders o JOIN service_sessions s ON s.id=o.session_id
        WHERE o.status <> 'Cancelado' AND s.subtotal_cents > 0
          AND date(s.closed_at,'localtime') BETWEEN ? AND ?""", dates):
        count += 1
        for item in json.loads(row["items_json"]):
            products[item["name"]] += item["quantity"]
    for row in db.execute("""
        SELECT method, sum(amount_cents) AS amount FROM payments p
        JOIN service_sessions s ON s.id=p.session_id
        WHERE s.subtotal_cents > 0 AND date(s.closed_at,'localtime') BETWEEN ? AND ?
        GROUP BY method""", dates):
        methods[row["method"]] = row["amount"]
    cancelled = db.execute("""
        SELECT id, cancel_reason, total_cents FROM table_orders
        WHERE date(cancelled_at,'localtime') BETWEEN ? AND ? ORDER BY id DESC""", dates).fetchall()
    total = sum(daily.values())
    return dict(sales=sales, daily=sorted(daily.items()), tables=tables.most_common(),
                methods=methods.most_common(), products=products.most_common(15), count=count,
                cancelled=cancelled, total=total, peak=max(daily.values(), default=0) or 1,
                average=(total + len(sales) // 2) // len(sales) if sales else 0)


@admin.get("/relatorios")
@login_required
@roles_required("gerente")
def reports():
    today = date.today()
    starts = {"dia": today, "semana": today - timedelta(days=today.weekday()),
              "mes": today.replace(day=1)}
    period = request.args.get("periodo")
    try:
        if period in starts:
            first, last = starts[period], today
        else:
            first = date.fromisoformat(request.args.get("inicio", today.isoformat()))
            last = date.fromisoformat(request.args.get("fim", today.isoformat()))
        if not 0 <= (last - first).days <= 365:
            raise ValueError
    except ValueError:
        abort(400, "Escolha um intervalo válido de até 366 dias.")
    db = get_db()
    if not db.in_transaction:
        db.execute("BEGIN")
    return render_template("reports.html", first=first, last=last, **sales_summary(db, first, last))


@admin.get("/impressoes")
@login_required
def print_history():
    events = get_db().execute("""
        SELECT order_id, state, datetime(created_at,'localtime') AS moment
        FROM print_events ORDER BY id DESC LIMIT 200""").fetchall()
    return render_template("print_history.html", events=events, printer=configured_printer(),
                           demo=current_app.config.get("SIMULATED_PRINT", False))


@admin.route("/configuracoes", methods=["GET", "POST"])
@login_required
@roles_required("gerente")
def settings():
    from .__main__ import menu_address
    db = get_db()
    database = Path(current_app.config["DATABASE"])
    root = Path(current_app.config.get("CONFIG_ROOT", ROOT))
    demo = current_app.config.get("SIMULATED_PRINT", False)
    printers = []
    if request.args.get("detectar") or "printer" in request.form:
        try:
            _, printers = detect_windows_devices()
        except (OSError, subprocess.SubprocessError, ValueError, KeyError):
            flash("Falha ao consultar as impressoras do Windows.", "error")
    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "backup":
                folder = database.parent.parent / "backups" / ("demonstracao" if demo else "manuais")
                saved = backup_database(database, folder)
                message = f"Cópia verificada em {saved.parent.name}/{saved.name}."
            elif action == "url" and not demo:
                address = menu_address(request.form.get("address", "").strip())
                write_setting(root / "endereco-cardapio.txt", address)
                message = "Endereço salvo. Reinicie o sistema antes de gerar os códigos QR."
            elif action == "printer" and not demo:
                name = request.form.get("printer", "")
                if name not in printers:
                    abort(400)
                write_setting(root / "impressora-comandas.txt", name)
                message = "Impressora configurada. Confira a fila de comandas."
            else:
                abort(400)
            with db:
                audit(db, "config." + action)
            flash(message)
        except (OSError, sqlite3.Error, argparse.ArgumentTypeError):
            flash("Não foi possível concluir. Confira o endereço e o acesso à pasta.", "error")
        return redirect(url_for("admin.settings"), code=303)
    return render_template("settings.html", address=current_app.config["MENU_URL"],
                           printer=configured_printer(), printers=printers, demo=demo)
