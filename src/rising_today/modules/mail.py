from rising_today.module_base import BaseModule
from rising_today.i18n import _


class MailModule(BaseModule):
    """
    STUB — pendiente de conectores concretos (Gmail/Outlook/IMAP) sobre
    BaseAuthProvider. Solo debe mostrar Asunto/Remitente/Hora — nunca leer
    el correo completo (fuera de alcance del v1).
    """

    name = "mail"
    refresh_interval = None

    def fetch(self):
        return {"configured": False, "message": _("Sin cuenta de correo configurada.")}
