"""Acesso ao painel mediado pelo iniciador local do Windows."""

import re
import secrets
from contextlib import closing
from hashlib import sha256
from time import time

from werkzeug.security import generate_password_hash

from .db import connect
from .staff import has_staff

TICKET_LIFETIME = 60
TICKET_FORMAT = re.compile(r"[A-Za-z0-9_-]{43}")


def ensure_local_administrator(database):
    with closing(connect(database)) as db, db:
        db.execute(
            """INSERT INTO administrator (id, password_hash, session_key) VALUES (1, ?, ?)
               ON CONFLICT(id) DO NOTHING""",
            (generate_password_hash(secrets.token_urlsafe(32)), secrets.token_hex(32)),
        )


def panel_access_url(database, port):
    ticket = secrets.token_urlsafe(32)
    digest = sha256(ticket.encode()).hexdigest()
    now = int(time())
    with closing(connect(database)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if has_staff(db):
            return f"http://127.0.0.1:{port}/admin/entrar"
        db.execute("DELETE FROM local_admin_tickets WHERE expires_at <= ?", (now,))
        db.execute("INSERT INTO local_admin_tickets VALUES (?, ?)", (digest, now + TICKET_LIFETIME))
    return f"http://127.0.0.1:{port}/admin/acesso-local#{ticket}"


def consume_ticket(db, ticket):
    if not TICKET_FORMAT.fullmatch(ticket) or has_staff(db):
        return False
    consumed = db.execute(
        "DELETE FROM local_admin_tickets WHERE digest = ? AND expires_at > ?",
        (sha256(ticket.encode()).hexdigest(), int(time())),
    )
    return consumed.rowcount == 1
