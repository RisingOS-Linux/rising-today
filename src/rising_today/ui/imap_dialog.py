"""Formulario para cargar o quitar la cuenta de correo IMAP."""

import threading

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk

from rising_today import mail_accounts
from rising_today.api.imap_mail import fetch_mailbox, ImapAuthError, ImapError
from rising_today.i18n import _


def show_imap_dialog(parent, on_changed):
    """on_changed() se llama despues de guardar o quitar la cuenta."""
    account = mail_accounts.get_account()

    dialog = Gtk.Window(transient_for=parent, modal=True)
    dialog.set_title(_("Cuenta IMAP"))
    dialog.set_default_size(420, -1)

    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    root.set_margin_top(12)
    root.set_margin_bottom(12)
    root.set_margin_start(12)
    root.set_margin_end(12)
    dialog.set_child(root)

    def add_field(title, widget):
        root.append(Gtk.Label(label=title, xalign=0))
        root.append(widget)
        return widget

    host_entry = add_field(_("Servidor IMAP"), Gtk.Entry())
    port_entry = add_field(_("Puerto (SSL)"), Gtk.Entry())
    user_entry = add_field(_("Usuario"), Gtk.Entry())
    password_entry = add_field(_("Contraseña"), Gtk.PasswordEntry())
    password_entry.set_show_peek_icon(True)
    webmail_entry = add_field(_("Webmail (opcional)"), Gtk.Entry())

    port_entry.set_text(str(account["port"]) if account else "993")
    if account:
        host_entry.set_text(account["host"])
        user_entry.set_text(account["user"])
        webmail_entry.set_text(account.get("webmail", ""))

    save_button = Gtk.Button(label=_("Probar y guardar"))
    remove_button = Gtk.Button(label=_("Quitar cuenta"))
    remove_button.set_visible(account is not None)
    root.append(save_button)
    root.append(remove_button)

    status_label = Gtk.Label(label="", wrap=True, xalign=0)
    root.append(status_label)

    def set_busy(busy):
        save_button.set_sensitive(not busy)
        remove_button.set_sensitive(not busy)

    def finish(message, ok):
        set_busy(False)
        status_label.set_label(message)
        if ok:
            password_entry.set_text("")
            remove_button.set_visible(mail_accounts.get_account() is not None)
            on_changed()
        return False

    def run(task, success_message):
        def worker():
            try:
                task()
            except ImapAuthError:
                message = _("El servidor rechazó el usuario o la contraseña.")
            except ImapError as exc:
                message = _("No se pudo conectar: {0}").format(exc)
            except Exception as exc:  # llavero o disco
                message = _("No se pudo guardar: {0}").format(exc)
            else:
                GLib.idle_add(finish, success_message, True)
                return
            GLib.idle_add(finish, message, False)

        set_busy(True)
        threading.Thread(target=worker, daemon=True).start()

    def on_save(_widget):
        host = host_entry.get_text().strip()
        user = user_entry.get_text().strip()
        port = port_entry.get_text().strip()
        password = password_entry.get_text()
        webmail = webmail_entry.get_text()
        if not (host and user and password):
            status_label.set_label(_("Completá todos los campos."))
            return
        if not (port.isdigit() and 0 < int(port) < 65536):
            status_label.set_label(_("El puerto no es válido."))
            return

        def task():
            fetch_mailbox(host, int(port), user, password)
            mail_accounts.save_account(host, port, user, password, webmail)

        status_label.set_label(_("Probando conexión..."))
        run(task, _("Cuenta guardada."))

    def on_remove(_widget):
        def task():
            mail_accounts.remove_account()

        status_label.set_label("")
        run(task, _("Cuenta quitada."))

    save_button.connect("clicked", on_save)
    password_entry.connect("activate", on_save)
    remove_button.connect("clicked", on_remove)
    dialog.present()
