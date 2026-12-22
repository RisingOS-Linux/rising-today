import json
import urllib.request
import urllib.error

from rising_today.module_base import BaseModule, TemporaryFailureMixin
from rising_today.i18n import _
from rising_today.location import get_current_location

OPEN_METEO_URL = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude={lat}&longitude={lon}"
    "&current=temperature_2m,weather_code,is_day,wind_speed_10m,relative_humidity_2m"
    "&daily=sunrise,sunset"
    "&hourly=precipitation_probability,weather_code"
    "&timezone=auto"
)

RAIN_CODES = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99}


def describe_weather(code, is_day=True):
    """(icono simbolico, condicion) para un codigo WMO de Open-Meteo."""
    night = "" if is_day else "-night"
    groups = (
        ((0,), "clear" + night, _("Despejado")),
        ((1,), "clear" + night, _("Mayormente despejado")),
        ((2,), "few-clouds" + night, _("Parcialmente nublado")),
        ((3,), "overcast", _("Nublado")),
        ((45, 48), "fog", _("Niebla")),
        ((51, 53, 55), "showers-scattered", _("Llovizna")),
        ((56, 57), "showers-scattered", _("Llovizna helada")),
        ((61, 63, 65), "showers", _("Lluvia")),
        ((66, 67), "showers", _("Lluvia helada")),
        ((71, 73, 75, 77), "snow", _("Nieve")),
        ((80, 81, 82), "showers", _("Chaparrones")),
        ((85, 86), "snow", _("Chaparrones de nieve")),
        ((95, 96, 99), "storm", _("Tormenta")),
    )
    for codes, icon, condition in groups:
        if code in codes:
            return "weather-{0}-symbolic".format(icon), condition
    return None, ""


def format_details(current):
    """Linea de viento y humedad; omite lo que no venga."""
    parts = []
    wind = current.get("wind_speed_10m")
    if wind is not None:
        parts.append(_("Viento {0} km/h").format(round(wind)))
    humidity = current.get("relative_humidity_2m")
    if humidity is not None:
        parts.append(_("Humedad {0} %").format(round(humidity)))
    return " \u00b7 ".join(parts)


def format_sun(daily):
    """Amanecer y atardecer de hoy, en hora local de la ubicacion."""
    parts = []
    for key, text in (("sunrise", _("Amanece {0}")), ("sunset", _("Atardece {0}"))):
        values = daily.get(key) or []
        if values and values[0]:
            parts.append(text.format(values[0][-5:]))
    return " \u00b7 ".join(parts)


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
        icon, condition = describe_weather(
            current.get("weather_code"), current.get("is_day", 1)
        )

        return {
            "temperature": current.get("temperature_2m"),
            "message": message,
            "icon": icon,
            "condition": condition,
            "details": format_details(current),
            "sun": format_sun(payload.get("daily", {})),
            "city": location.get("city", ""),
        }

    def _build_message(self, current, hourly):
        codes = hourly.get("weather_code", [])
        probs = hourly.get("precipitation_probability", [])
        times = hourly.get("time", [])

        now = current.get("time", "")
        for when, code, prob in zip(times, codes, probs):
            # Solo lo que queda de hoy, en hora local de la ubicacion
            if when[:10] != now[:10] or when[:13] < now[:13]:
                continue
            if code in RAIN_CODES and (prob or 0) >= 50:
                return _("Hoy lloverá alrededor de las {0}hs. No olvides paraguas \u2602").format(when[-5:])

        temp = current.get("temperature_2m")
        if temp is not None and temp >= 30:
            return _("Día caluroso, hidratate bien.")
        if temp is not None and temp <= 5:
            return _("Día frío, abrigate.")
        return _("Buen día para tus planes de hoy.")
