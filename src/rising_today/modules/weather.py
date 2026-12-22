import json
import urllib.request
import urllib.error

from rising_today.module_base import BaseModule, TemporaryFailureMixin
from rising_today.i18n import _
from rising_today.location import get_current_location

OPEN_METEO_URL = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude={lat}&longitude={lon}"
    "&current=temperature_2m,weather_code"
    "&hourly=precipitation_probability,weather_code"
    "&timezone=auto"
)

RAIN_CODES = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99}


class WeatherModule(TemporaryFailureMixin, BaseModule):
    """
    Clima via Open-Meteo (sin API key). No solo temperatura/icono: genera
    un mensaje contextual (ej. avisar lluvia proxima con la hora).
    Ubicacion dinamica: GeoIP automatico en el primer arranque, con
    posibilidad de correccion manual (ver location.py).
    """

    name = "weather"
    refresh_interval = 1800  # 30 minutos

    def __init__(self, on_update, timeout=6):
        super().__init__(on_update)
        self.timeout = timeout

    def failure_text(self):
        return _("No se pudo cargar el clima, reintentando...")

    def fetch(self):
        location = get_current_location()
        url = OPEN_METEO_URL.format(lat=location["lat"], lon=location["lon"])
        try:
            with urllib.request.urlopen(url, timeout=self.timeout) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
            return self.temporary_failure(exc)

        current = payload.get("current", {})
        hourly = payload.get("hourly", {})
        message = self._build_message(current, hourly)

        return {
            "temperature": current.get("temperature_2m"),
            "message": message,
            "city": location.get("city", ""),
        }

    def _build_message(self, current, hourly):
        codes = hourly.get("weather_code", [])
        probs = hourly.get("precipitation_probability", [])
        times = hourly.get("time", [])

        for i, code in enumerate(codes):
            if code in RAIN_CODES and i < len(probs) and probs[i] >= 50:
                hour = times[i][-5:] if i < len(times) else "?"
                return _("Hoy lloverá alrededor de las {0}hs. No olvides paraguas \u2602").format(hour)

        temp = current.get("temperature_2m")
        if temp is not None and temp >= 30:
            return _("Día caluroso, hidratate bien.")
        if temp is not None and temp <= 5:
            return _("Día frío, abrigate.")
        return _("Buen día para tus planes de hoy.")
