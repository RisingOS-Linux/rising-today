from datetime import datetime

from rising_today.module_base import BaseModule


class ClockModule(BaseModule):
    """Hora y fecha actual — no usa red, se refresca cada 30 segundos."""

    name = "clock"
    refresh_interval = 30
    refresh_on_resume = True  # al mostrar el panel la hora tiene que estar al dia

    def fetch(self):
        now = datetime.now()
        return {
            "time": now.strftime("%H:%M"),
            "date": now.strftime("%A, %d de %B"),
        }
