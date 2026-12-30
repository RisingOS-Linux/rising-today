"""
Cliente IMAP de solo lectura.

La bandeja se abre con EXAMINE y las cabeceras se piden con BODY.PEEK, asi
nada queda marcado como leido. Solo se piden remitente, asunto, fecha y
estado; nunca el cuerpo del mensaje.
"""

import email.policy
import email.utils
import imaplib
import ssl
import time
from datetime import datetime, timedelta
from email.parser import BytesHeaderParser

from rising_today.i18n import _

MAX_RESULTS = 5
NEW_LIMIT = 50
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
FETCH_ITEMS = "(FLAGS INTERNALDATE BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])"


class ImapError(Exception):
    """Fallo temporal o del servidor: se reintenta."""


class ImapAuthError(Exception):
    """El servidor rechazo el usuario o la contraseña."""


def _connect(host, port, user, password, timeout):
    conn = imaplib.IMAP4_SSL(
        host, port, ssl_context=ssl.create_default_context(), timeout=timeout
    )
    try:
        credentials = "\0{0}\0{1}".format(user, password).encode("utf-8")
        conn.authenticate("PLAIN", lambda _challenge: credentials)
    except imaplib.IMAP4.abort:
        raise
    except imaplib.IMAP4.error as exc:
        conn.shutdown()
        raise ImapAuthError(str(exc))
    return conn


def _check(response):
    status, data = response
    if status != "OK":
        raise ImapError("IMAP {0}: {1}".format(status, data))
    return data


def _search(conn, *criteria):
    data = _check(conn.search(None, *criteria))
    return data[0].split() if data and data[0] else []


def _records(data):
    """Une cada respuesta FETCH: [metadatos, cabeceras]."""
    records = []
    for part in data:
        if isinstance(part, tuple):
            records.append([part[0], part[1]])
        elif records and part:
            records[-1][0] += b" " + part
    return records


def _received(meta):
    parsed = imaplib.Internaldate2tuple(meta)
    return time.mktime(parsed) if parsed else 0


def _header(headers, name, default):
    try:
        value = headers.get(name)
    except (ValueError, IndexError, LookupError):
        return default
    return str(value).strip() if value else default


def _parse(meta, raw_headers):
    headers = BytesHeaderParser(policy=email.policy.default).parsebytes(raw_headers)
    name, address = email.utils.parseaddr(_header(headers, "From", ""))
    received = _received(meta)

    time_str = ""
    if received:
        dt = datetime.fromtimestamp(received)
        today = dt.date() == datetime.now().date()
        time_str = dt.strftime("%H:%M" if today else "%d/%m")

    return {
        "subject": _header(headers, "Subject", _("(sin asunto)")),
        "sender": name or address or "?",
        "time": time_str,
        "unread": b"\\Seen" not in imaplib.ParseFlags(meta),
        "received": received,
    }


def _count_new_today(conn):
    midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    # SINCE compara solo la fecha del servidor: se pide desde ayer y se filtra aca
    since = midnight - timedelta(days=1)
    since_str = "{0}-{1}-{2}".format(since.day, MONTHS[since.month - 1], since.year)
    ids = _search(conn, "UNSEEN", "UNDELETED", "SINCE", since_str)
    if not ids:
        return 0
    wanted = b",".join(ids[-(NEW_LIMIT + 1):]).decode("ascii")
    data = _check(conn.fetch(wanted, "(INTERNALDATE)"))
    return sum(
        1 for part in data
        if part and _received(part[0] if isinstance(part, tuple) else part)
        >= midnight.timestamp()
    )


def fetch_mailbox(host, port, user, password, max_results=MAX_RESULTS, timeout=10):
    """
    Devuelve {"messages": [...], "new_today": int}. Cada mensaje trae
    "subject", "sender", "time", "unread" y "received" (epoch, para ordenar).
    Lanza ImapAuthError o ImapError.
    """
    conn = None
    try:
        conn = _connect(host, port, user, password, timeout)
        _check(conn.select("INBOX", readonly=True))

        messages = []
        ids = _search(conn, "UNDELETED")[-max_results:]
        if ids:
            wanted = b",".join(ids).decode("ascii")
            data = _check(conn.fetch(wanted, FETCH_ITEMS))
            messages = [_parse(meta, raw) for meta, raw in _records(data)]
            messages.sort(key=lambda m: m["received"], reverse=True)

        return {"messages": messages, "new_today": _count_new_today(conn)}
    except (imaplib.IMAP4.error, OSError, ValueError) as exc:
        raise ImapError(str(exc))
    finally:
        if conn is not None:
            try:
                conn.logout()
            except (imaplib.IMAP4.error, OSError):
                pass
