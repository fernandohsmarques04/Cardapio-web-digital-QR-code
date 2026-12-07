"""Histórico transacional da fila. O spooler não confirma a saída do papel."""


def install_history(db):
    db.execute("""CREATE TABLE IF NOT EXISTS print_events(
        id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES table_orders(id),
        state TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS print_added AFTER INSERT ON table_orders
        BEGIN INSERT INTO print_events(order_id,state) VALUES(NEW.id,NEW.print_state); END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS print_changed AFTER UPDATE OF print_state ON table_orders
        WHEN OLD.print_state <> NEW.print_state
        BEGIN INSERT INTO print_events(order_id,state) VALUES(NEW.id,NEW.print_state); END""")
