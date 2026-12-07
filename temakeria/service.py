"""Atendimentos e caixa. As mutações ocorrem sob BEGIN IMMEDIATE do chamador."""

import hashlib
import json
import re
import secrets

PAYMENT_METHODS = {"cash": "Dinheiro", "pix": "Pix", "debit": "Débito", "credit": "Crédito"}
NEXT_STATUS = {"Recebido": "Em preparo", "Em preparo": "Pronto", "Pronto": "Entregue"}


def migrate_service(db):
    # PRAGMA user_version identifica o formato do catálogo, inclusive nos backups antigos.
    db.execute("""CREATE TABLE IF NOT EXISTS service_migrations (
        version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    if db.execute("SELECT 1 FROM service_migrations WHERE version = 1").fetchone():
        return
    db.execute("""CREATE TABLE service_sessions (
        id INTEGER PRIMARY KEY, table_id INTEGER NOT NULL REFERENCES dining_tables(id),
        table_number INTEGER NOT NULL, opened_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        opened_by TEXT NOT NULL, access_code TEXT, closed_at TEXT, closed_by TEXT,
        subtotal_cents INTEGER, discount_cents INTEGER NOT NULL DEFAULT 0,
        discount_reason TEXT NOT NULL DEFAULT '', total_cents INTEGER,
        CHECK ((closed_at IS NULL AND access_code IS NOT NULL AND total_cents IS NULL) OR
               (closed_at IS NOT NULL AND access_code IS NULL AND closed_by IS NOT NULL
                AND total_cents IS NOT NULL AND subtotal_cents IS NOT NULL AND total_cents >= 0
                AND discount_cents >= 0 AND subtotal_cents = total_cents + discount_cents))
    )""")
    db.execute("CREATE UNIQUE INDEX one_open_service ON service_sessions(table_id) WHERE closed_at IS NULL")
    db.execute("CREATE INDEX service_closed ON service_sessions(closed_at)")
    for column in (
        "session_id INTEGER REFERENCES service_sessions(id)",
        "status TEXT NOT NULL DEFAULT 'Recebido' CHECK (status IN ('Recebido','Em preparo','Pronto','Entregue','Cancelado'))",
        "cancelled_at TEXT", "cancel_reason TEXT", "source TEXT NOT NULL DEFAULT 'legado'",
        "created_by TEXT", "request_hash TEXT",
    ):
        db.execute(f"ALTER TABLE table_orders ADD COLUMN {column}")
    db.execute("CREATE INDEX orders_session ON table_orders(session_id, status)")
    db.execute("""CREATE TABLE payments (
        id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL REFERENCES service_sessions(id),
        method TEXT NOT NULL CHECK (method IN ('Dinheiro','Pix','Débito','Crédito')),
        amount_cents INTEGER NOT NULL CHECK(amount_cents > 0), created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(session_id, method))""")
    db.execute("""CREATE TABLE service_events (
        id INTEGER PRIMARY KEY, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        actor TEXT NOT NULL, action TEXT NOT NULL, table_id INTEGER REFERENCES dining_tables(id),
        session_id INTEGER REFERENCES service_sessions(id), order_id INTEGER REFERENCES table_orders(id),
        detail TEXT NOT NULL DEFAULT '')""")
    db.execute("CREATE INDEX events_session ON service_events(session_id)")
    db.executemany(
        "INSERT INTO dining_tables(number, token) VALUES (?, ?) ON CONFLICT(number) DO NOTHING",
        [(n, secrets.token_urlsafe(24)) for n in range(1, 11)],
    )
    db.execute("INSERT INTO service_migrations(version) VALUES (1)")


def record(db, actor, action, *, table_id=None, session_id=None, order_id=None, detail=""):
    db.execute("""INSERT INTO service_events(actor, action, table_id, session_id, order_id, detail)
                  VALUES (?, ?, ?, ?, ?, ?)""", (actor, action, table_id, session_id, order_id, detail))


def open_table(db, table_id, actor):
    row = db.execute("SELECT number FROM dining_tables WHERE id = ? AND active = 1", (table_id,)).fetchone()
    if not row or current_service(db, table_id):
        raise ValueError("Mesa indisponível ou já ocupada.")
    code = f"{secrets.randbelow(1000000):06d}"
    sid = db.execute("""INSERT INTO service_sessions(table_id, table_number, opened_by, access_code)
                        VALUES (?, ?, ?, ?)""", (table_id, row["number"], actor, code)).lastrowid
    record(db, actor, "Abertura", table_id=table_id, session_id=sid)
    return sid


def current_service(db, table_id):
    return db.execute("SELECT * FROM service_sessions WHERE table_id = ? AND closed_at IS NULL",
                      (table_id,)).fetchone()


def get_service(db, sid, *, active=False):
    row = db.execute("SELECT * FROM service_sessions WHERE id = ?", (sid,)).fetchone()
    if not row or (active and row["closed_at"]):
        raise ValueError("Atendimento encerrado ou inexistente.")
    return row


def order_history(db, sid):
    return [dict(row, items=json.loads(row["items_json"])) for row in db.execute(
        "SELECT * FROM table_orders WHERE session_id = ? ORDER BY id DESC", (sid,))]


def bill(db, sid):
    return db.execute("""SELECT COALESCE(sum(total_cents), 0) FROM table_orders
                         WHERE session_id = ? AND status <> 'Cancelado'""", (sid,)).fetchone()[0]


def clean_note(value):
    if not isinstance(value, str) or len(value) > 200 or any(
            ord(c) < 32 and not c.isspace() or 0xD800 <= ord(c) <= 0xDFFF for c in value):
        raise ValueError("Use até 200 caracteres de texto.")
    return " ".join(value.split())


def save_order(db, service, data, actor, source):
    from .orders import KEY_PATTERN, calculate_order, order_products

    key = data.get("key")
    if not isinstance(key, str) or not KEY_PATTERN.fullmatch(key):
        raise ValueError("Identificador de pedido inválido.")
    notes = clean_note(data.get("notes", ""))
    lines = data.get("items")
    tid, sid = service["table_id"], service["id"]
    digest = hashlib.sha256(json.dumps([sid, source, actor, lines, notes], sort_keys=True).encode()).hexdigest()
    previous = db.execute("SELECT id, request_hash FROM table_orders WHERE table_id = ? AND request_key = ?",
                          (tid, key)).fetchone()
    if previous:
        if previous["request_hash"] != digest:
            raise ValueError("Chave já utilizada em outro pedido. Confira a conta.")
        return previous["id"], False
    items, total = calculate_order(order_products(db), lines)
    number = db.execute("""INSERT INTO table_orders
        (table_id, session_id, request_key, request_hash, items_json, notes, total_cents, created_by, source)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (tid, sid, key, digest, json.dumps(items, ensure_ascii=False), notes, total, actor, source)).lastrowid
    record(db, actor, "Recebido", table_id=tid, session_id=sid, order_id=number)
    return number, True


def change_status(db, number, status, reason, actor):
    row = db.execute("SELECT * FROM table_orders WHERE id = ?", (number,)).fetchone()
    if not row:
        raise ValueError("Pedido inexistente.")
    get_service(db, row["session_id"], active=True)
    cancel = status == "Cancelado"
    reason = clean_note(reason) if cancel else ""
    if cancel and not reason:
        raise ValueError("Informe o motivo do cancelamento.")
    if row["status"] == "Cancelado" or (not cancel and status != NEXT_STATUS.get(row["status"], "")):
        raise ValueError("Transição inválida. Atualize a lista de pedidos.")
    if not status:
        raise ValueError("Informe o status.")
    db.execute("""UPDATE table_orders SET status = ?, cancel_reason = ?,
                  cancelled_at = CASE WHEN ? THEN CURRENT_TIMESTAMP END WHERE id = ?""",
               (status, reason or None, cancel, number))
    record(db, actor, status, table_id=row["table_id"], session_id=row["session_id"],
           order_id=number, detail=reason)
    return row["session_id"]


def money(value):
    match = re.fullmatch(r"([0-9]{1,12})(?:[,.]([0-9]{1,2}))?", value.strip() or "0")
    if not match:
        raise ValueError("Valor inválido. Use reais com até duas casas decimais.")
    return int(match[1]) * 100 + int((match[2] or "").ljust(2, "0"))


def settle(db, sid, form, actor):
    service = get_service(db, sid, active=True)
    subtotal = bill(db, sid)
    if str(subtotal) != form.get("subtotal"):
        raise ValueError("A conta mudou. Atualize e confira os pedidos antes de receber.")
    if db.execute("""SELECT 1 FROM table_orders WHERE session_id = ?
                     AND status NOT IN ('Entregue', 'Cancelado')""", (sid,)).fetchone():
        raise ValueError("Conclua os pedidos pendentes antes de fechar a conta.")
    discount = money(form.get("discount", ""))
    reason = clean_note(form.get("reason", "")) if discount else ""
    if discount and (discount > subtotal or not reason):
        raise ValueError("Confira o desconto e informe o motivo.")
    amounts = {method: money(form.get(key, "")) for key, method in PAYMENT_METHODS.items()}
    if sum(amounts.values()) != subtotal - discount:
        raise ValueError("A soma dos pagamentos deve ser igual ao total da conta.")
    db.executemany("INSERT INTO payments(session_id, method, amount_cents) VALUES (?, ?, ?)",
                   [(sid, method, amount) for method, amount in amounts.items() if amount])
    db.execute("""UPDATE service_sessions SET access_code = NULL, closed_at = CURRENT_TIMESTAMP, closed_by = ?,
                  subtotal_cents = ?, discount_cents = ?, discount_reason = ?, total_cents = ? WHERE id = ?""",
               (actor, subtotal, discount, reason, subtotal - discount, sid))
    if discount:
        record(db, actor, "Desconto", table_id=service["table_id"], session_id=sid, detail=reason)
    record(db, actor, "Fechamento", table_id=service["table_id"], session_id=sid)
