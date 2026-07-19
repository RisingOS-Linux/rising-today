from rising_today.module_base import BaseModule
from rising_today.i18n import _


class TasksModule(BaseModule):
    """
    STUB — pendiente de conectores concretos (Google Tasks/Microsoft To
    Do/Todoist/Nextcloud Tasks) sobre BaseAuthProvider. Si no hay ninguna
    integracion configurada, el fallback es el sistema de tareas local
    (a implementar junto con los conectores).
    """

    name = "tasks"
    refresh_interval = None

    def fetch(self):
        return {"configured": False, "message": _("Sin integración de tareas configurada.")}
