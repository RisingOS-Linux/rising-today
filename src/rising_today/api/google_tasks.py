"""
Llamadas de solo lectura a Google Tasks API v1.

v1 consulta unicamente la lista de tareas por defecto ("@default") —
soporte para multiples listas queda para una iteracion siguiente.

Nota de diseno: NO se filtra por fecha de vencimiento. La mayoria de las
tareas en Google Tasks se crean sin "due date" (uso tipico como lista
simple de pendientes), asi que filtrar por "vence hoy" dejaba afuera
practicamente todo. Se muestran todas las tareas pendientes (no
completadas) de la lista por defecto, con un limite razonable.
"""

import json
import urllib.error
import urllib.parse
import urllib.request

TASKS_ENDPOINT = "https://www.googleapis.com/tasks/v1/lists/@default/tasks"
MAX_RESULTS = 25


class GoogleApiError(Exception):
    pass


def fetch_pending_tasks(access_token, timeout=10):
    """
    Devuelve una lista de dicts {"title", "notes"} con las tareas
    pendientes
    (no completadas, no ocultas) de la lista por defecto, en el orden
    que las devuelve la API (orden de la lista en Google Tasks).
    Lanza GoogleApiError si la API responde con error — el modulo que
    llama decide como degradar.
    """
    params = {
        "showCompleted": "false",
        "showHidden": "false",
        "maxResults": str(MAX_RESULTS),
    }
    url = TASKS_ENDPOINT + "?" + urllib.parse.urlencode(params)

    request = urllib.request.Request(
        url, headers={"Authorization": "Bearer {0}".format(access_token)}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise GoogleApiError(
            "Google Tasks respondio {0}: {1}".format(exc.code, body)
        )
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise GoogleApiError("No se pudo contactar Google Tasks: {0}".format(exc))

    tasks = []
    for item in payload.get("items", []):
        title = item.get("title", "").strip()
        if title:
            notes = item.get("notes", "").strip() or None
            tasks.append({"title": title, "notes": notes})
    return tasks
