from rising_today.module_base import BaseModule, TemporaryFailureMixin
from rising_today.i18n import _
from rising_today.auth.google_auth import (
    GoogleAuthProvider, GoogleAuthNotConfigured, GoogleAuthTemporaryError,
)
from rising_today.api.google_calendar import fetch_todays_events, GoogleApiError


class CalendarModule(TemporaryFailureMixin, BaseModule):
    """
    "Mis citas para hoy" — v1 solo Google Calendar (calendario primario).
    Solo lectura, nunca crea/edita eventos (fuera de alcance del v1).
    """

    name = "calendar"
    refresh_interval = 900
    data_key = "events"

    def __init__(self, on_update):
        super().__init__(on_update)
        self._auth = GoogleAuthProvider()

    def failure_text(self):
        return _("No se pudo cargar la agenda, reintentando...")

    def fetch(self):
        if not self._auth.is_authenticated():
            return {"configured": False, "message": _("Sin proveedor de calendario configurado.")}

        try:
            access_token = self._auth.get_token()
            events = fetch_todays_events(access_token)
        except GoogleAuthNotConfigured:
            return {"configured": False, "message": _("Sin proveedor de calendario configurado.")}
        except PermissionError:
            return {"configured": False, "message": _("La sesión de Google venció, reconectá.")}
        except (GoogleApiError, GoogleAuthTemporaryError) as exc:
            # Fallo temporal (sin red, timeout, 429/5xx): NO es una desconexion.
            return self.temporary_failure(exc)

        if not events:
            return {"configured": True, "events": [], "message": _("Sin citas para hoy.")}

        return {"configured": True, "events": events, "message": None}

    def connect_google(self):
        """Llamado desde la UI (thread aparte) al tocar 'Conectar Google'."""
        self._auth.authenticate()
        self.refresh_now()
