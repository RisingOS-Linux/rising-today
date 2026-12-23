from datetime import datetime

from rising_today.module_base import BaseModule
from rising_today.i18n import _


class ClockModule(BaseModule):
    """Hora y fecha actual — no usa red, se refresca en cada cambio de minuto."""

    name = "clock"
    refresh_interval = 60
    refresh_on_resume = True  # al mostrar el panel la hora tiene que estar al dia

    def fetch(self):
        now = datetime.now()
        # La proxima lectura cae justo despues del cambio de minuto
        self.retry_in = 60.05 - now.second - now.microsecond / 1e6
        return {
            "time": now.strftime("%H:%M"),
            "date": now.strftime(_("%A, %d de %B")),
        }
