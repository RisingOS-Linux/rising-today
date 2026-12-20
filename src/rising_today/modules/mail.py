from rising_today.module_base import BaseModule, TemporaryFailureMixin
from rising_today.i18n import _
from rising_today.auth.google_auth import (
    GoogleAuthProvider, GoogleAuthNotConfigured, GoogleAuthTemporaryError,
)
from rising_today.api.google_mail import fetch_recent_messages, GoogleApiError


class MailModule(TemporaryFailureMixin, BaseModule):
    """
    "Últimos correos recibidos" — v1 solo Gmail. Muestra unicamente
    Asunto/Remitente/Hora (scope gmail.metadata, nunca el cuerpo). Click
    en un mensaje abre el hilo en Gmail web (el cliente externo), nunca
    lee el correo completo dentro de Rising Today.
    """

    name = "mail"
    refresh_interval = 900
    data_key = "messages"

    def __init__(self, on_update):
        super().__init__(on_update)
        self._auth = GoogleAuthProvider()

    def failure_text(self):
        return _("No se pudo cargar el correo, reintentando...")

    def fetch(self):
        if not self._auth.is_authenticated():
            return {"configured": False, "message": _("Sin cuenta de correo configurada.")}

        try:
            access_token = self._auth.get_token()
            messages = fetch_recent_messages(access_token)
        except GoogleAuthNotConfigured:
            return {"configured": False, "message": _("Sin cuenta de correo configurada.")}
        except PermissionError:
            return {"configured": False, "message": _("La sesión de Google venció, reconectá.")}
        except (GoogleApiError, GoogleAuthTemporaryError) as exc:
            # Fallo temporal (sin red, timeout, 429/5xx): NO es una desconexion.
            return self.temporary_failure(exc)

        if not messages:
            return {"configured": True, "messages": [], "message": _("Sin correos nuevos.")}

        return {"configured": True, "messages": messages, "message": None}
