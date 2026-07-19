import os

from rising_today.module_base import BaseModule

NOTES_PATH = os.path.expanduser("~/.local/share/rising-today/notes.txt")


class NotesModule(BaseModule):
    """
    Notas personales de texto libre. Solo disco local, sin red — se carga
    una vez al arrancar (refresh_interval=None); se guarda on-demand desde
    la UI vía save().
    """

    name = "notes"
    refresh_interval = None

    def fetch(self):
        os.makedirs(os.path.dirname(NOTES_PATH), exist_ok=True)
        if not os.path.exists(NOTES_PATH):
            return ""
        with open(NOTES_PATH, "r", encoding="utf-8") as f:
            return f.read()

    def save(self, text):
        os.makedirs(os.path.dirname(NOTES_PATH), exist_ok=True)
        with open(NOTES_PATH, "w", encoding="utf-8") as f:
            f.write(text)
