import urllib.request
import urllib.error
import xml.etree.ElementTree as ET

from rising_today.module_base import BaseModule

# Fuentes de fabrica — el usuario podra agregar las suyas en una etapa
# siguiente (UI de "agregar fuente" fuera de alcance del v1 de este esqueleto).
DEFAULT_FEEDS = [
    "https://www.infobae.com/arc/outboundfeeds/rss/",
]

MAX_ITEMS_PER_FEED = 5


class NewsModule(BaseModule):
    """Noticias destacadas vía RSS, sin dependencias externas (stdlib)."""

    name = "news"
    refresh_interval = 1800  # 30-60 min, arrancamos en el piso del rango

    def __init__(self, on_update, feeds=None, timeout=6):
        super().__init__(on_update)
        self.feeds = feeds or DEFAULT_FEEDS
        self.timeout = timeout

    def fetch(self):
        items = []
        for feed_url in self.feeds:
            items.extend(self._fetch_feed(feed_url))
        return items or None  # None = no pisar cache si todo fallo

    def _fetch_feed(self, feed_url):
        try:
            with urllib.request.urlopen(feed_url, timeout=self.timeout) as resp:
                root = ET.fromstring(resp.read())
        except (urllib.error.URLError, TimeoutError, ET.ParseError, OSError):
            return []

        entries = []
        for item in root.findall("./channel/item")[:MAX_ITEMS_PER_FEED]:
            title = item.findtext("title", default="").strip()
            link = item.findtext("link", default="").strip()
            if title:
                entries.append({"title": title, "link": link})
        return entries
