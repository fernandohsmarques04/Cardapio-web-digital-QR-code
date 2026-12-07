"""Rotinas locais de preservação. Nunca removem cópias do operador."""

from contextlib import closing
from datetime import date
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sqlite3

from .db import backup_database, connect

LOGGER = logging.getLogger("temakeria")


def setup_logging(database):
    path = Path(database).parent
    path.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(path / "operacao.log", maxBytes=1048576, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    LOGGER.addHandler(handler)
    LOGGER.setLevel(logging.INFO)


def before_upgrade(database):
    if not database.is_file() or not database.stat().st_size:
        return
    with closing(connect(database, readonly=True)) as db:
        legacy = db.execute("PRAGMA user_version").fetchone()[0] == 1 and not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='service_migrations'"
        ).fetchone()
    if legacy:
        backup_database(database, database.parent.parent / "backups" / "antes-da-integracao")


def daily_backup(database):
    folder = database.parent.parent / "backups" / "diarios"
    if not any(folder.glob(f"temakeria-{date.today().isoformat()}_*.sqlite3")):
        return backup_database(database, folder)


def backup_loop(database, stopped):
    while not stopped.is_set():
        try:
            if daily_backup(database):
                LOGGER.info("Backup diário verificado.")
        except (OSError, sqlite3.Error):
            LOGGER.exception("Falha no backup diário. Confira espaço e permissões.")
        stopped.wait(1800)
