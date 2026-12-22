import os
import sqlite3

from rising_today.module_base import BaseModule
from rising_today.desktop_apps import default_curated_launchers

DB_PATH = os.path.expanduser("~/.local/share/rising-today/launchers.db")


class LaunchersModule(BaseModule):
    """
    Lanzadores de apps favoritas, en orden alfabetico estable (el uso se
    cuenta, pero no cambia el orden). Solo SQLite local, sin red.
    """

    name = "launchers"
    refresh_interval = None  # se recalcula on-demand (al registrar un uso)

    def __init__(self, on_update):
        super().__init__(on_update)
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        self._init_db()
        self._seed_defaults_if_empty()

    def _init_db(self):
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS launchers (
                    desktop_id TEXT PRIMARY KEY,
                    label TEXT NOT NULL,
                    exec_cmd TEXT NOT NULL,
                    icon TEXT,
                    use_count INTEGER NOT NULL DEFAULT 0
                )
                """
            )

    def fetch(self):
        with sqlite3.connect(DB_PATH) as conn:
            rows = conn.execute(
                "SELECT desktop_id, label, exec_cmd, icon, use_count "
                "FROM launchers ORDER BY label ASC"
            ).fetchall()
        return [
            {"id": r[0], "label": r[1], "exec": r[2], "icon": r[3], "uses": r[4]}
            for r in rows
        ]

    def _seed_defaults_if_empty(self):
        """
        Solo en el primer arranque (tabla vacia): precarga navegador,
        terminal, gestor de archivos y editor de texto ya instalados,
        para que la columna no arranque vacia. Nunca inventa apps que
        no existen en el sistema.
        """
        with sqlite3.connect(DB_PATH) as conn:
            count = conn.execute("SELECT COUNT(*) FROM launchers").fetchone()[0]
        if count == 0:
            for app in default_curated_launchers():
                self.add_launcher(app["id"], app["name"], app["exec"], app["icon"])

    def add_launcher(self, desktop_id, label, exec_cmd, icon=None):
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO launchers (desktop_id, label, exec_cmd, icon) "
                "VALUES (?, ?, ?, ?)",
                (desktop_id, label, exec_cmd, icon),
            )
        self._notify_refresh()

    def remove_launcher(self, desktop_id):
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("DELETE FROM launchers WHERE desktop_id = ?", (desktop_id,))
        self._notify_refresh()

    def register_use(self, desktop_id):
        """Llamar cada vez que el usuario abre una app desde el lanzador."""
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                "UPDATE launchers SET use_count = use_count + 1 WHERE desktop_id = ?",
                (desktop_id,),
            )
        self._notify_refresh()

    def _notify_refresh(self):
        data = self.fetch()
        self._cache = data
        self._on_update(self, data)
