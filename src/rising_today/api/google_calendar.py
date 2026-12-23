"""
Llamadas de solo lectura a Google Calendar API v3.

v1 consulta unicamente el calendario primario ("primary") del usuario —
mostrar eventos de TODOS los calendarios a los que tiene acceso (via
calendarList) queda para una iteracion siguiente, una vez validado que
esto anda bien de punta a punta.
"""

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, time as dtime
from rising_today.i18n import _

EVENTS_ENDPOINT = "https://www.googleapis.com/calendar/v3/calendars/primary/events"


class GoogleApiError(Exception):
    pass


def _today_bounds_iso():
    """
    Devuelve (timeMin, timeMax) en RFC3339 para el dia de hoy completo,
    en la zona horaria local del sistema.
    """
    now = datetime.now().astimezone()
    start = datetime.combine(now.date(), dtime.min, tzinfo=now.tzinfo)
    end = datetime.combine(now.date(), dtime.max, tzinfo=now.tzinfo)
    return start.isoformat(), end.isoformat()


API_BASE = "https://www.googleapis.com/calendar/v3/"
HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


def _get_json(path, access_token, timeout):
    request = urllib.request.Request(
        API_BASE + path, headers={"Authorization": "Bearer {0}".format(access_token)}
    )
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _add_colors(events, access_token, timeout):
    """
    Color de cada evento: etiqueta, colorId clasico o el del calendario.
    Es un adorno: si falla, los eventos salen sin "color".
    """
    try:
        calendar = _get_json("calendars/primary", access_token, timeout)
        labels = {
            label.get("id"): label.get("backgroundColor")
            for label in calendar.get("labelProperties", {}).get("eventLabels", [])
        }
        default = _get_json("users/me/calendarList/primary", access_token, timeout).get("backgroundColor")
        classic = {}
        if any(e["color_id"] and not labels.get(e["label_id"]) for e in events):
            classic = _get_json("colors", access_token, timeout).get("event", {})
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        print("[rising-today] calendar: sin colores: {0}".format(exc))
        return

    for event in events:
        color = (labels.get(event["label_id"])
                 or classic.get(event["color_id"], {}).get("background")
                 or default)
        if color and HEX_COLOR.fullmatch(color):
            event["color"] = color


def fetch_todays_events(access_token, timeout=10):
    """
    Devuelve una lista de dicts {"summary", "start", "all_day"} con los
    eventos de hoy del calendario primario, ordenados por hora de inicio.
    Lanza GoogleApiError si la API responde con error (401/403/etc.) —
    el modulo que llama a esto decide como degradar (no romper la UI).
    """
    time_min, time_max = _today_bounds_iso()
    params = {
        "timeMin": time_min,
        "timeMax": time_max,
        "singleEvents": "true",
        "orderBy": "startTime",
    }
    url = EVENTS_ENDPOINT + "?" + urllib.parse.urlencode(params)

    request = urllib.request.Request(
        url, headers={"Authorization": "Bearer {0}".format(access_token)}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise GoogleApiError(
            "Google Calendar respondio {0}: {1}".format(exc.code, body)
        )
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise GoogleApiError("No se pudo contactar Google Calendar: {0}".format(exc))

    events = []
    for item in payload.get("items", []):
        summary = item.get("summary", _("(sin título)"))
        start_info = item.get("start", {})
        end_info = item.get("end", {})
        ids = {"label_id": item.get("eventLabelId"), "color_id": item.get("colorId")}
        location = " ".join(item.get("location", "").split())
        if "dateTime" in start_info:
            dt = datetime.fromisoformat(start_info["dateTime"])
            end = ""
            if "dateTime" in end_info:
                end = datetime.fromisoformat(end_info["dateTime"]).strftime("%H:%M")
            events.append({"summary": summary, "start": dt.strftime("%H:%M"), "end": end,
                           "location": location, "all_day": False, **ids})
        elif "date" in start_info:
            events.append({"summary": summary, "start": None, "end": "",
                           "location": location, "all_day": True, **ids})

    if events:
        _add_colors(events, access_token, timeout)
    return events
