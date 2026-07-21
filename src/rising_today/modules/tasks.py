from rising_today.module_base import BaseModule
from rising_today.i18n import _
from rising_today.auth.google_auth import GoogleAuthProvider, GoogleAuthNotConfigured
from rising_today.api.google_tasks import fetch_pending_tasks, GoogleApiError


class TasksModule(BaseModule):
    """
    "Mis tareas para hoy" — v1 solo Google Tasks (lista por defecto).
    Reusa la misma sesion de GoogleAuthProvider que CalendarModule: si el
    usuario ya conecto Google desde la Agenda, esto funciona sin pedir
    login de nuevo (mismo token, ya incluye el scope tasks.readonly).
    """

    name = "tasks"
    refresh_interval = 900

    def __init__(self, on_update):
        super().__init__(on_update)
        self._auth = GoogleAuthProvider()

    def fetch(self):
        if not self._auth.is_authenticated():
            return {"configured": False, "message": _("Sin integración de tareas configurada.")}

        try:
            access_token = self._auth.get_token()
            tasks = fetch_pending_tasks(access_token)
        except GoogleAuthNotConfigured:
            return {"configured": False, "message": _("Sin integración de tareas configurada.")}
        except PermissionError:
            return {"configured": False, "message": _("La sesión de Google venció, reconectá.")}
        except GoogleApiError:
            return None

        if not tasks:
            return {"configured": True, "tasks": [], "message": _("Sin tareas pendientes.")}

        return {"configured": True, "tasks": tasks, "message": None}
