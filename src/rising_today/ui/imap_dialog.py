"""Lista y formulario de las cuentas de correo IMAP."""

import threading

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk

from rising_today import mail_accounts
from rising_today.api.imap_mail import fetch_mailbox, ImapAuthError, ImapError
from rising_today.i18n import _


def show_imap_dialog(parent, on_changed):
    """on_changed() se llama despues de guardar o quitar una cuenta."""
    dialog = Gtk.Window(transient_for=parent, modal=True)
    dialog.set_title(_("Cuenta IMAP"))
    dialog.set_default_size(420, -1)

    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    root.set_margin_top(12)
    root.set_margin_bottom(12)
    root.set_margin_start(12)
    root.set_margin_end(12)
    dialog.set_child(root)

    root.append(Gtk.Label(label=_("Cuentas actuales:"), xalign=0))
    accounts_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    scrolled = Gtk.ScrolledWindow()
    scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scrolled.set_max_content_height(140)
    scrolled.set_propagate_natural_height(True)
    scrolled.set_child(accounts_box)
    root.append(scrolled)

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
    port_entry.set_text("993")

    save_button = Gtk.Button(label=_("Probar y guardar"))
    root.append(save_button)

    status_label = Gtk.Label(label="", wrap=True, xalign=0)
    root.append(status_label)

    def set_busy(busy):
        save_button.set_sensitive(not busy)
        accounts_box.set_sensitive(not busy)

    def refresh_list():
        child = accounts_box.get_first_child()
        while child is not None:
            accounts_box.remove(child)
            child = accounts_box.get_first_child()

        accounts = mail_accounts.get_accounts()
        if not accounts:
            accounts_box.append(Gtk.Label(label=_("Todavía no hay cuentas."), xalign=0))
        for account in accounts:
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            text = "{0} \u2014 {1}".format(account["user"], account["host"])
            label = Gtk.Label(label=text, xalign=0, wrap=True)
            label.set_hexpand(True)
            remove_button = Gtk.Button(label="\u2715")
            remove_button.add_css_class("flat")
            remove_button.set_tooltip_text(_("Quitar cuenta"))
            remove_button.connect("clicked", on_remove, account)
            row.append(label)
            row.append(remove_button)
            accounts_box.append(row)

    def finish(message, ok, saved):
        set_busy(False)
        status_label.set_label(message)
        if ok:
            if saved:  # queda listo para cargar otra cuenta
                for entry in (host_entry, user_entry, password_entry, webmail_entry):
                    entry.set_text("")
                port_entry.set_text("993")
            refresh_list()
            on_changed()
        return False

    def run(task, success_message, saved):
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
                GLib.idle_add(finish, success_message, True, saved)
                return
            GLib.idle_add(finish, message, False, saved)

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
        run(task, _("Cuenta guardada."), True)

    def on_remove(_widget, account):
        status_label.set_label("")
        run(lambda: mail_accounts.remove_account(account), _("Cuenta quitada."), False)

    save_button.connect("clicked", on_save)
    password_entry.connect("activate", on_save)
    refresh_list()
    dialog.present()
