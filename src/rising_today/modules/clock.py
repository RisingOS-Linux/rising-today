from datetime import datetime

from rising_today.module_base import BaseModule


class ClockModule(BaseModule):
    """Hora y fecha actual — no usa red, se refresca cada 30 segundos."""

    name = "clock"
    refresh_interval = 30

    def fetch(self):
        now = datetime.now()
        return {
            "time": now.strftime("%H:%M"),
            "date": now.strftime("%A, %d de %B"),
        }
