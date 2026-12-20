from rising_today.module_base import BaseModule
from rising_today.i18n import _
from rising_today.auth.google_auth import (
    GoogleAuthProvider, GoogleAuthNotConfigured, GoogleAuthTemporaryError,
)
from rising_today.api.google_mail import fetch_recent_messages, GoogleApiError

# Segundos hasta reintentar tras un fallo temporal (el ciclo normal es de 900).
RETRY_SECONDS = 60


class MailModule(BaseModule):
    """
    "Últimos correos recibidos" — v1 solo Gmail. Muestra unicamente
    Asunto/Remitente/Hora (scope gmail.metadata, nunca el cuerpo). Click
    en un mensaje abre el hilo en Gmail web (el cliente externo), nunca
    lee el correo completo dentro de Rising Today.
    """

    name = "mail"
    refresh_interval = 900

    def __init__(self, on_update):
        super().__init__(on_update)
        self._auth = GoogleAuthProvider()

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
            print("[rising-today] correo: fallo temporal: {0}".format(exc))
            return self._failure_data()

        if not messages:
            return {"configured": True, "messages": [], "message": _("Sin correos nuevos.")}

        return {"configured": True, "messages": messages, "message": None}

    def _failure_data(self):
        """
        Estado de un fallo temporal: los ultimos correos conocidos con un
        aviso (stale), o un mensaje si todavia no habia nada. Pide reintentar
        pronto en vez de esperar el ciclo completo.
        """
        self.retry_in = RETRY_SECONDS
        last = self.get_cache()
        if last and last.get("configured") and not last.get("failed"):
            data = dict(last)
            data["stale"] = True
            return data
        return {
            "configured": True,
            "failed": True,
            "messages": [],
            "message": _("No se pudo cargar el correo, reintentando..."),
        }

    def on_fetch_error(self, exc):
        """Error imprevisto (ya logueado, ej. el keyring): tambien es temporal."""
        data = self._failure_data()
        self._cache = data
        self._on_update(self, data)
