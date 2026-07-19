from rising_today.module_base import BaseModule
from rising_today.i18n import _


class CalendarModule(BaseModule):
    """
    STUB — pendiente de conectores concretos (Google Calendar/Outlook/
    CalDAV) sobre BaseAuthProvider. Por ahora solo informa que no hay
    proveedor configurado.
    """

    name = "calendar"
    refresh_interval = None

    def fetch(self):
        return {"configured": False, "message": _("Sin proveedor de calendario configurado.")}
