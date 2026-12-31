"""
Llamadas de solo lectura a Gmail API v1 — SOLO metadata (Asunto,
Remitente, Hora), nunca el cuerpo del mensaje. Esto es coherente con el
scope usado (gmail.metadata) y con la spec de Rising Today: mostrar
metadata, abrir el cliente externo (Gmail web) para leer el correo
completo.
"""

import email.utils
import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from rising_today.i18n import _

LIST_ENDPOINT = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
GET_ENDPOINT = "https://gmail.googleapis.com/gmail/v1/users/me/messages/{id}"
GMAIL_THREAD_URL = "https://mail.google.com/mail/u/0/#all/{thread_id}"

MAX_RESULTS = 8


class GoogleApiError(Exception):
    pass


def _get_json(url, access_token, timeout):
    request = urllib.request.Request(
        url, headers={"Authorization": "Bearer {0}".format(access_token)}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise GoogleApiError("Gmail respondio {0}: {1}".format(exc.code, body))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise GoogleApiError("No se pudo contactar Gmail: {0}".format(exc))


def _extract_sender_name(from_header):
    """'Juan Perez <juan@ejemplo.com>' -> 'Juan Perez'. Si no hay nombre, el email tal cual."""
    name, addr = email.utils.parseaddr(from_header or "")
    return name or addr or "?"


def fetch_recent_messages(access_token, max_results=MAX_RESULTS, timeout=10):
    """
    Devuelve una lista de dicts {"subject", "sender", "time", "thread_id"}
    con los ultimos correos de la bandeja de entrada. Lanza GoogleApiError
    si la API responde con error.
    """
    skip = set()
    for category in SKIP_CATEGORIES:
        skip.update(_list_ids(access_token, [category], timeout))
    inbox = _list_ids(access_token, ["INBOX"], timeout)

    messages = []
    for msg_id in [i for i in inbox if i not in skip][:max_results]:
        detail_params = urllib.parse.urlencode(
            [("format", "metadata"), ("metadataHeaders", "Subject"), ("metadataHeaders", "From")]
        )
        detail_url = GET_ENDPOINT.format(id=msg_id) + "?" + detail_params
        detail = _get_json(detail_url, access_token, timeout)

        headers = {h["name"]: h["value"] for h in detail.get("payload", {}).get("headers", [])}
        subject = headers.get("Subject", _("(sin asunto)"))
        sender = _extract_sender_name(headers.get("From"))

        internal_date_ms = int(detail.get("internalDate", "0"))
        time_str = ""
        if internal_date_ms:
            dt = datetime.fromtimestamp(internal_date_ms / 1000).astimezone()
            today = dt.date() == datetime.now().date()
            time_str = dt.strftime("%H:%M" if today else "%d/%m")

        messages.append({
            "subject": subject,
            "sender": sender,
            "time": time_str,
            "unread": "UNREAD" in detail.get("labelIds", []),
            "thread_id": detail.get("threadId", msg_id),
            "received": internal_date_ms / 1000,
        })

    return messages


# CATEGORY_UPDATES cuenta: asi marca la API correos que la web muestra en "Principal"
SKIP_CATEGORIES = ("CATEGORY_PROMOTIONS", "CATEGORY_SOCIAL", "CATEGORY_FORUMS")
NEW_LIMIT = 50
_received_ms = {}  # id -> internalDate (no cambia nunca)


def _unread_ids(access_token, label, timeout):
    return _list_ids(access_token, [label, "UNREAD"], timeout)


def _list_ids(access_token, labels, timeout):
    """Ids que tienen todas esas etiquetas, los mas nuevos primero (max. 500)."""
    params = urllib.parse.urlencode(
        [("labelIds", label) for label in labels] + [("maxResults", "500")]
    )
    payload = _get_json(LIST_ENDPOINT + "?" + params, access_token, timeout)
    return [item["id"] for item in payload.get("messages", [])]


def count_new_today(access_token, timeout=10):
    """
    Sin leer de la bandeja llegados hoy, sin las categorias automaticas.
    Deja de contar al pasar NEW_LIMIT.
    """
    skip = set()
    for category in SKIP_CATEGORIES:
        skip.update(_unread_ids(access_token, category, timeout))
    midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    midnight_ms = midnight.timestamp() * 1000

    count = 0
    for msg_id in _unread_ids(access_token, "INBOX", timeout):  # mas nuevos primero
        if msg_id in skip:
            continue
        if msg_id not in _received_ms:
            url = GET_ENDPOINT.format(id=msg_id) + "?format=metadata&metadataHeaders=From"
            detail = _get_json(url, access_token, timeout)
            _received_ms[msg_id] = int(detail.get("internalDate", "0"))
        if _received_ms[msg_id] < midnight_ms:
            break
        count += 1
        if count > NEW_LIMIT:
            break
    return count


def thread_url(thread_id):
    return GMAIL_THREAD_URL.format(thread_id=thread_id)
