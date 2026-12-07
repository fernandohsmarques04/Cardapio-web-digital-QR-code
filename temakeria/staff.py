"""Contas individuais, sessões revogáveis e auditoria do painel local."""

import re
import secrets
from hashlib import sha256
from time import time

from flask import g, session
from werkzeug.security import generate_password_hash

ROLES = {"gerente": "Gerente", "caixa": "Caixa", "atendente": "Atendente"}
LOGIN = re.compile(r"[a-z0-9][a-z0-9._-]{2,39}")
SESSION_SECONDS = 8 * 3600


def initialize_staff(db):
    db.execute("""CREATE TABLE IF NOT EXISTS staff (
        id INTEGER PRIMARY KEY,
        login TEXT NOT NULL UNIQUE COLLATE NOCASE,
        name TEXT NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK (role IN ('gerente', 'caixa', 'atendente')),
        active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1))
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS panel_sessions (
        digest TEXT PRIMARY KEY,
        staff_id INTEGER REFERENCES staff(id),
        expires_at INTEGER NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS admin_audit (
        id INTEGER PRIMARY KEY,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        actor TEXT NOT NULL,
        action TEXT NOT NULL,
        detail TEXT NOT NULL
    )""")


def has_staff(db):
    # Uma conta desativada nunca reabre o modo de instalação.
    return db.execute("SELECT 1 FROM staff LIMIT 1").fetchone() is not None


def audit(db, action, detail=""):
    db.execute("INSERT INTO admin_audit(actor, action, detail) VALUES (?, ?, ?)",
               (g.get("actor", "anônimo"), action, detail))


def session_digest():
    return sha256(session.get("sid", "").encode()).hexdigest()


def restore_identity(db):
    if not session.get("authenticated"):
        return
    if "sid" in session:
        row = db.execute(
            """SELECT s.staff_id, u.login, u.role, u.active FROM panel_sessions s
               LEFT JOIN staff u ON s.staff_id = u.id
               WHERE s.digest = ? AND s.expires_at > ?""", (session_digest(), int(time())),
        ).fetchone()
        if row and row["active"]:
            g.staff_id, g.actor, g.role = row["staff_id"], row["login"], row["role"]
            return
        if not row or row["staff_id"] is not None:
            session.clear()
            return
    # Uma instalação configurada exige sessão registrada, inclusive no modo local.
    elif db.execute("SELECT 1 FROM administrator").fetchone():
        session.clear()
        return
    if has_staff(db):
        session.clear()
        return
    g.staff_id, g.actor, g.role = None, "admin-local", "gerente"


def start_session(db, employee=None):
    now = int(time())
    db.execute("DELETE FROM panel_sessions WHERE expires_at <= ? OR digest = ?", (now, session_digest()))
    session.clear()
    session.update(authenticated=True, sid=secrets.token_urlsafe(32))
    g.actor = employee["login"] if employee else "admin-local"
    db.execute("INSERT INTO panel_sessions VALUES (?, ?, ?)",
               (session_digest(), employee["id"] if employee else None, now + SESSION_SECONDS))
    audit(db, "Entrada no painel")


def end_session(db):
    db.execute("DELETE FROM panel_sessions WHERE digest = ?", (session_digest(),))
    audit(db, "Saída do painel")
    session.clear()


def save_staff(db, form, employee_id):
    name = form.get("name", "").strip()
    login = form.get("login", "").strip().lower()
    role = form.get("role", "")
    password = form.get("password", "")
    active = employee_id is None or "active" in form
    if not 1 <= len(name) <= 80 or not name.isprintable() or role not in ROLES:
        raise ValueError("Confira o nome e o perfil.")
    if not LOGIN.fullmatch(login) or login == "admin-local":
        raise ValueError("Use um login de 3 a 40 caracteres com letras sem acento, números, ponto, hífen ou sublinhado.")
    if password or employee_id is None:
        if not 12 <= len(password) <= 128 or password.isspace():
            raise ValueError("Use uma senha de 12 a 128 caracteres.")
        if password != form.get("confirm"):
            raise ValueError("As senhas não coincidem.")
    password_hash = generate_password_hash(password) if password else None
    with db:
        db.execute("BEGIN IMMEDIATE")
        first = not has_staff(db)
        if first and role != "gerente":
            raise ValueError("O primeiro cadastro deve ser de um gerente.")
        if not first and g.staff_id is None:
            raise ValueError("A equipe já foi ativada. Entre novamente.")
        if not first and not db.execute(
            """SELECT 1 FROM panel_sessions s JOIN staff u ON u.id=s.staff_id
               WHERE s.digest=? AND u.id=? AND s.expires_at>? AND u.role='gerente' AND u.active=1""",
            (session_digest(), g.staff_id, int(time())),
        ).fetchone():
            raise ValueError("Sua sessão foi encerrada. Entre novamente.")
        if employee_id is None:
            db.execute("INSERT INTO staff(login, name, role, password_hash) VALUES (?, ?, ?, ?)",
                       (login, name, role, password_hash))
            if first:
                db.execute("DELETE FROM local_admin_tickets")
                db.execute("DELETE FROM panel_sessions")
            audit(db, "Cadastro de funcionário", f"{login} · {role}")
        else:
            if employee_id == g.staff_id and (not active or role != "gerente"):
                raise ValueError("Outro gerente deve alterar seu perfil ou desativar sua conta.")
            result = db.execute(
                """UPDATE staff SET name=?, role=?, active=?, password_hash=COALESCE(?, password_hash)
                   WHERE id=? AND login=?""", (name, role, active, password_hash, employee_id, login),
            )
            if not result.rowcount:
                raise ValueError("Login inválido. Reabra o cadastro.")
            db.execute("DELETE FROM panel_sessions WHERE staff_id=?", (employee_id,))
            state = "ativo" if active else "inativo"
            changed = " · senha alterada" if password else ""
            audit(db, "Alteração de funcionário", f"{login} · {role} · {state}{changed}")
    return first or employee_id == g.staff_id
