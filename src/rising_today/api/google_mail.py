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
    list_params = {
        "maxResults": str(max_results),
        "labelIds": "INBOX",
    }
    list_url = LIST_ENDPOINT + "?" + urllib.parse.urlencode(list_params)
    list_payload = _get_json(list_url, access_token, timeout)

    messages = []
    for item in list_payload.get("messages", []):
        detail_params = urllib.parse.urlencode(
            [("format", "metadata"), ("metadataHeaders", "Subject"), ("metadataHeaders", "From")]
        )
        detail_url = GET_ENDPOINT.format(id=item["id"]) + "?" + detail_params
        detail = _get_json(detail_url, access_token, timeout)

        headers = {h["name"]: h["value"] for h in detail.get("payload", {}).get("headers", [])}
        subject = headers.get("Subject", "(sin asunto)")
        sender = _extract_sender_name(headers.get("From"))

        internal_date_ms = int(detail.get("internalDate", "0"))
        time_str = ""
        if internal_date_ms:
            dt = datetime.fromtimestamp(internal_date_ms / 1000).astimezone()
            time_str = dt.strftime("%H:%M")

        messages.append({
            "subject": subject,
            "sender": sender,
            "time": time_str,
            "thread_id": detail.get("threadId", item["id"]),
        })

    return messages


def thread_url(thread_id):
    return GMAIL_THREAD_URL.format(thread_id=thread_id)
