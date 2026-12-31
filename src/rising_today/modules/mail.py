import time
import traceback

from rising_today import mail_accounts
from rising_today.module_base import BaseModule
from rising_today.i18n import _
from rising_today.auth.google_auth import GoogleAuthProvider, GoogleAuthNotConfigured
from rising_today.api.google_mail import (
    fetch_recent_messages, count_new_today, GoogleApiError, NEW_LIMIT,
)
from rising_today.api.imap_mail import (
    fetch_mailbox, ImapAuthError, NEW_LIMIT as IMAP_NEW_LIMIT,
)

RETRY_SECONDS = 60
MAX_PER_ACCOUNT = 10


def new_mail_summary(count, limit=NEW_LIMIT):
    if count == 0:
        return _("No tenés correos nuevos hoy.")
    if count == 1:
        return _("Tenés 1 correo nuevo hoy")
    if count > limit:
        return _("Tenés más de {0} correos nuevos hoy").format(limit)
    return _("Tenés {0} correos nuevos hoy").format(count)


def _section(title, messages=None, summary=None, message=None):
    messages = messages or []
    if not messages and message is None:
        message = _("Sin correos nuevos.")
    return {
        "title": title,
        "messages": messages,
        "summary": summary if messages else None,
        "message": message,
        "stale": False,
    }


class MailModule(BaseModule):
    """
    "Últimos correos recibidos": una sección para Gmail y una por cada cuenta
    IMAP. Muestra unicamente Asunto/Remitente/Hora, nunca el cuerpo.

    Cada cuenta conserva sus ultimos datos por separado: si una falla, las
    demas se actualizan igual.
    """

    name = "mail"
    refresh_interval = 300

    def __init__(self, on_update):
        super().__init__(on_update)
        self._auth = GoogleAuthProvider()
        self._last = {}  # clave de cuenta -> ultima seccion valida
        self._rejected = {}  # clave -> (contraseña rechazada, cuando)

    def fetch(self):
        gmail, google_connected = self._gmail_section()
        sections = [] if gmail is None else [gmail]
        sections.extend(self._imap_sections())
        data = {
            "configured": bool(sections),
            "google": google_connected,
            "sections": sections,
        }
        if not sections:
            data["message"] = _("Sin cuenta de correo configurada.")
        return data

    def _temporary_failure(self, key, title, exc):
        print("[rising-today] mail ({0}): fallo temporal: {1}".format(title, exc))
        self.retry_in = RETRY_SECONDS
        last = self._last.get(key)
        if last:
            return dict(last, stale=True)
        return _section(title, message=_("No se pudo cargar el correo, reintentando..."))

    def _gmail_section(self):
        """Devuelve (seccion o None, hay sesion de Google)."""
        title = "Gmail"
        try:
            if not self._auth.is_authenticated():
                self._last.pop("gmail", None)
                return None, False
            access_token = self._auth.get_token()
            messages = fetch_recent_messages(access_token, max_results=MAX_PER_ACCOUNT)
        except GoogleAuthNotConfigured:
            self._last.pop("gmail", None)
            return None, False
        except PermissionError:
            self._last.pop("gmail", None)
            expired = _("La sesión de Google venció, reconectá.")
            return _section(title, message=expired), False
        except Exception as exc:  # red, API o llavero: no es una desconexion
            if not isinstance(exc, (GoogleApiError, OSError)):
                traceback.print_exc()
            return self._temporary_failure("gmail", title, exc), True

        summary = None
        if messages:
            try:
                summary = new_mail_summary(count_new_today(access_token))
            except GoogleApiError as exc:
                print("[rising-today] mail: sin conteo: {0}".format(exc))
        self._last["gmail"] = _section(title, messages, summary)
        return self._last["gmail"], True

    def _imap_sections(self):
        accounts = mail_accounts.get_accounts()
        keys = [
            "imap:{0}@{1}".format(a["user"], a["host"]) for a in accounts
        ]
        # Se olvidan los datos de las cuentas que ya no estan
        for key in [k for k in self._last if k.startswith("imap:") and k not in keys]:
            del self._last[key]
        return [self._imap_section(a, k) for a, k in zip(accounts, keys)]

    def _imap_section(self, account, key):
        title = account["user"]
        rejected = _("El servidor rechazó el usuario o la contraseña.")
        try:
            password = mail_accounts.get_password(account)
            if password is None:
                missing = _("Falta la contraseña: volvé a cargar la cuenta.")
                return _section(title, message=missing)
            # Los reintentos rapidos de otra cuenta no deben repetir un login
            # rechazado: el servidor podria bloquear la IP.
            last_password, when = self._rejected.get(key, (None, 0))
            if password == last_password and time.monotonic() - when < self.refresh_interval:
                return _section(title, message=rejected)
            result = fetch_mailbox(
                account["host"], account["port"], account["user"], password,
                max_results=MAX_PER_ACCOUNT
            )
        except ImapAuthError:
            self._last.pop(key, None)
            self._rejected[key] = (password, time.monotonic())
            return _section(title, message=rejected)
        except Exception as exc:  # red, servidor o llavero
            return self._temporary_failure(key, title, exc)

        self._rejected.pop(key, None)
        for msg in result["messages"]:
            msg["webmail"] = account.get("webmail", "")
        summary = new_mail_summary(result["new_today"], IMAP_NEW_LIMIT)
        self._last[key] = _section(title, result["messages"], summary)
        return self._last[key]
