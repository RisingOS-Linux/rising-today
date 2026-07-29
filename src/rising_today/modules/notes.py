import os
import sqlite3

from rising_today.module_base import BaseModule

DB_PATH = os.path.expanduser("~/.local/share/rising-today/notes.db")


class NotesModule(BaseModule):
    """
    Notas personales apiladas: el usuario escribe y agrega con un boton
    "+"; cada nota queda como un item independiente en la pila (la mas
    nueva arriba), con su propio boton para eliminarla.
    """

    name = "notes"
    refresh_interval = None  # se recalcula on-demand (al agregar/quitar)

    def __init__(self, on_update):
        super().__init__(on_update)
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL
                )
                """
            )

    def fetch(self):
        with sqlite3.connect(DB_PATH) as conn:
            rows = conn.execute("SELECT id, text FROM notes ORDER BY id DESC").fetchall()
        return [{"id": r[0], "text": r[1]} for r in rows]

    def add_note(self, text):
        text = text.strip()
        if not text:
            return
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("INSERT INTO notes (text) VALUES (?)", (text,))
        self.refresh_now()

    def remove_note(self, note_id):
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        self.refresh_now()
