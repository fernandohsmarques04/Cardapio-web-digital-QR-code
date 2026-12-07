"""Fila de comandas e entrega à fila de impressão do Windows."""

from datetime import datetime, timezone
import json
import logging
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from . import ROOT, format_brl
from .db import connect

LOGGER = logging.getLogger(__name__)
PRINTER_FILE = ROOT / "impressora-comandas.txt"


def configured_printer():
    if sys.platform != "win32":
        return None
    try:
        return PRINTER_FILE.read_text(encoding="utf-8-sig").strip() or None
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError):
        LOGGER.error("Não foi possível ler o nome da impressora em %s.", PRINTER_FILE.name)
        return None


def local_time(timestamp):
    try:
        return datetime.fromisoformat(timestamp).replace(tzinfo=timezone.utc).astimezone().strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return timestamp


def receipt_lines(order):
    lines = [
        "TEMAKERIA DO IGOR",
        f"COMANDA {order['id']}  MESA {order['number']}",
        local_time(order["created_at"]),
        "",
    ]
    for item in json.loads(order["items_json"]):
        lines.append(f"{item['quantity']}x {item['name']}")
        lines.extend(f"  {option}" for option in item["options"])
        if item.get("notes"):
            lines.append(f"  Obs.: {item['notes']}")
        lines.append(f"  {format_brl(item['quantity'] * item['price_cents'])}")
    if order["notes"]:
        lines.append(f"Observação: {order['notes']}")
    lines.extend(["", f"TOTAL {format_brl(order['total_cents'])}"])
    return lines


def print_receipt(printer, order):
    script = Path(__file__).with_name("imprimir-comanda.ps1")
    with TemporaryDirectory(prefix="temakeria-comanda-") as temporary:
        payload = Path(temporary) / "comanda.json"
        payload.write_text(
            json.dumps({"printer": printer, "lines": receipt_lines(order)}, ensure_ascii=False),
            encoding="utf-8",
        )
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script.read_text(encoding="utf-8")],
            env=dict(os.environ, TEMAKERIA_PRINT_PAYLOAD=str(payload)), check=True, capture_output=True, timeout=30,
        )


def process_pending(database, printer, dispatch=print_receipt):
    with closing(connect(database)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            order = db.execute(
                """SELECT o.*, coalesce(s.table_number,t.number) AS number FROM table_orders o
                   LEFT JOIN service_sessions s ON s.id=o.session_id
                   JOIN dining_tables t ON t.id = o.table_id
                   WHERE print_state = 'pending' AND o.status <> 'Cancelado' ORDER BY o.id LIMIT 1"""
            ).fetchone()
            if order is None:
                return False
            db.execute("UPDATE table_orders SET print_state = 'sending' WHERE id = ?", (order["id"],))
        try:
            dispatch(printer, order)
        except (OSError, subprocess.SubprocessError):
            LOGGER.warning("Confira a impressão da comanda %s.", order["id"])
            state = "review"
        else:
            state = "sent"
        with db:
            db.execute("UPDATE table_orders SET print_state = ? WHERE id = ?", (state, order["id"]))
    return True


def recover_interrupted_prints(database):
    with closing(connect(database)) as db, db:
        db.execute("UPDATE table_orders SET print_state = 'review' WHERE print_state = 'sending'")


def simulate_receipt(printer, order):
    # Exercita a mesma formatação, sem chamar PowerShell ou o spooler.
    receipt_lines(order)
    LOGGER.info("Comanda simulada %s", order["id"])


def print_loop(database, stopped: Event, simulated=False):
    while not stopped.is_set():
        printer = "Simulação" if simulated else configured_printer()
        try:
            if printer and process_pending(database, printer, simulate_receipt if simulated else print_receipt):
                continue
        except sqlite3.Error:
            LOGGER.exception("Não foi possível processar a fila de comandas.")

        stopped.wait(2)
