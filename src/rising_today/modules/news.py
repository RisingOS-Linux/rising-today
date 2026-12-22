import html
import os
import re
import sqlite3
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET

from rising_today.module_base import BaseModule, TemporaryFailureMixin
from rising_today.i18n import _

DB_PATH = os.path.expanduser("~/.local/share/rising-today/feeds.db")

# Fuente de fabrica precargada solo en el primer arranque (tabla vacia).
DEFAULT_FEEDS = [
    "https://www.infobae.com/arc/outboundfeeds/rss/",
]

MAX_ITEMS_PER_FEED = 15


def clean_title(raw):
    """Titular en texto plano: sin etiquetas ni entidades HTML."""
    text = html.unescape(raw)
    text = re.sub(r"</?(br|p)\b[^<>]*>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"</?[a-zA-Z][^<>]*>", "", text)
    return " ".join(text.split())


class FeedValidationError(Exception):
    """La URL no es un feed RSS valido o no se pudo contactar."""


class NewsModule(TemporaryFailureMixin, BaseModule):
    """
    Noticias destacadas vía RSS. Las fuentes se guardan en SQLite y el
    usuario puede agregar/quitar las suyas (validadas al agregarlas, para
    no guardar URLs rotas silenciosamente).
    """

    name = "news"
    refresh_interval = 1800  # 30-60 min, arrancamos en el piso del rango
    data_key = "items"

    def __init__(self, on_update, timeout=6):
        super().__init__(on_update)
        self.timeout = timeout
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        self._init_db()
        self._seed_defaults_if_empty()

    def _init_db(self):
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS feeds (
                    url TEXT PRIMARY KEY
                )
                """
            )

    def _seed_defaults_if_empty(self):
        with sqlite3.connect(DB_PATH) as conn:
            count = conn.execute("SELECT COUNT(*) FROM feeds").fetchone()[0]
            if count == 0:
                for url in DEFAULT_FEEDS:
                    conn.execute("INSERT OR IGNORE INTO feeds (url) VALUES (?)", (url,))

    def list_feeds(self):
        with sqlite3.connect(DB_PATH) as conn:
            rows = conn.execute("SELECT url FROM feeds ORDER BY url ASC").fetchall()
        return [r[0] for r in rows]

    def add_feed(self, url):
        """
        Valida que la URL sea un feed RSS parseable ANTES de guardarla.
        Lanza FeedValidationError con un mensaje legible si falla -- la
        UI debe llamar esto desde un thread aparte (hace una request de
        red) y mostrar el mensaje sin cerrar el dialogo.
        """
        self._validate_feed(url)
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("INSERT OR IGNORE INTO feeds (url) VALUES (?)", (url,))
        self.refresh_now()

    def remove_feed(self, url):
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("DELETE FROM feeds WHERE url = ?", (url,))
        self.refresh_now()

    def _validate_feed(self, url):
        try:
            with urllib.request.urlopen(url, timeout=self.timeout) as resp:
                root = ET.fromstring(resp.read())
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise FeedValidationError("No se pudo conectar: {0}".format(exc))
        except ET.ParseError as exc:
            raise FeedValidationError("No es un XML válido: {0}".format(exc))

        if root.find("./channel/item") is None:
            raise FeedValidationError("No parece ser un feed RSS 2.0 válido (sin <channel><item>).")

    def failure_text(self):
        return _("No se pudieron cargar las noticias, reintentando...")

    def fetch(self):
        feeds = self.list_feeds()
        if not feeds:
            return {"items": [], "message": _("No hay fuentes RSS configuradas.")}

        items, errors = [], []
        for feed_url in feeds:
            try:
                items.extend(self._fetch_feed(feed_url))
            except (urllib.error.URLError, TimeoutError, ET.ParseError, ValueError, OSError) as exc:
                errors.append(exc)

        if len(errors) == len(feeds):
            # Sin titulares previos no hay nada que conservar como "stale"
            if not (self._cache or {}).get("items"):
                self._cache = None
            return self.temporary_failure(errors[0])
        return {"items": items, "message": None}

    def _fetch_feed(self, feed_url):
        with urllib.request.urlopen(feed_url, timeout=self.timeout) as resp:
            root = ET.fromstring(resp.read())

        entries = []
        for item in root.findall("./channel/item")[:MAX_ITEMS_PER_FEED]:
            title = clean_title(item.findtext("title", default=""))
            link = item.findtext("link", default="").strip()
            if title:
                entries.append({"title": title, "link": link})
        return entries
