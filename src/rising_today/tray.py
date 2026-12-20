"""
Icono en la bandeja del sistema (StatusNotifierItem), el protocolo que usan
Waybar, Quickshell/DankMaterialShell, KDE y xfce4-statusnotifier-plugin.
Implementado con Gio/GDBus puro: sin dependencias extra ni librerias GTK3.

- Clic izquierdo (Activate) -> on_activate().
- Se registra solo en el StatusNotifierWatcher de la sesion y se vuelve a
  registrar si el host de la bandeja se reinicia.
- `available` indica si el icono esta efectivamente registrado: la app lo
  usa para decidir si cerrar la ventana la oculta o termina el proceso.

Todos los callbacks corren en el main loop de GLib (el mismo de GTK).
"""

import os

from gi.repository import Gio, GLib

WATCHER_NAME = "org.kde.StatusNotifierWatcher"
WATCHER_PATH = "/StatusNotifierWatcher"
WATCHER_IFACE = "org.kde.StatusNotifierWatcher"
ITEM_PATH = "/StatusNotifierItem"

_ITEM_XML = """
<node>
  <interface name="org.kde.StatusNotifierItem">
    <property name="Category" type="s" access="read"/>
    <property name="Id" type="s" access="read"/>
    <property name="Title" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="WindowId" type="u" access="read"/>
    <property name="IconName" type="s" access="read"/>
    <property name="IconThemePath" type="s" access="read"/>
    <property name="ItemIsMenu" type="b" access="read"/>
    <method name="ContextMenu">
      <arg type="i" name="x" direction="in"/>
      <arg type="i" name="y" direction="in"/>
    </method>
    <method name="Activate">
      <arg type="i" name="x" direction="in"/>
      <arg type="i" name="y" direction="in"/>
    </method>
    <method name="SecondaryActivate">
      <arg type="i" name="x" direction="in"/>
      <arg type="i" name="y" direction="in"/>
    </method>
    <method name="Scroll">
      <arg type="i" name="delta" direction="in"/>
      <arg type="s" name="orientation" direction="in"/>
    </method>
    <signal name="NewTitle"/>
    <signal name="NewIcon"/>
    <signal name="NewStatus">
      <arg type="s" name="status"/>
    </signal>
  </interface>
</node>
"""


class StatusNotifierTray:
    def __init__(self, icon_name, title, icon_theme_path="",
                 on_activate=None, on_availability=None, app_id=None):
        self._icon_name = icon_name
        self._app_id = app_id or icon_name
        self._title = title
        self._icon_theme_path = icon_theme_path
        self._on_activate = on_activate
        self._on_availability = on_availability
        self._connection = None
        self._reg_id = 0
        self._own_id = 0
        self._watch_id = 0
        self._bus_name = "org.freedesktop.StatusNotifierItem-{0}-1".format(os.getpid())
        self._name_acquired = False
        self._watcher_present = False
        self.available = False

    # --- ciclo de vida -------------------------------------------------

    def start(self):
        """Exporta el item y espera al watcher. False si no hay bus de sesion."""
        try:
            self._connection = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            node = Gio.DBusNodeInfo.new_for_xml(_ITEM_XML)
            self._reg_id = self._connection.register_object(
                ITEM_PATH, node.interfaces[0],
                self._on_method_call, self._on_get_property, None,
            )
        except GLib.Error as exc:
            print("[rising-today] bandeja: no se pudo exportar el icono: {0}".format(exc.message))
            self._connection = None
            return False

        self._own_id = Gio.bus_own_name_on_connection(
            self._connection, self._bus_name, Gio.BusNameOwnerFlags.NONE,
            self._on_name_acquired, self._on_name_lost,
        )
        self._watch_id = Gio.bus_watch_name_on_connection(
            self._connection, WATCHER_NAME, Gio.BusNameWatcherFlags.NONE,
            self._on_watcher_appeared, self._on_watcher_vanished,
        )
        return True

    def stop(self):
        if self._connection is None:
            return
        if self._watch_id:
            Gio.bus_unwatch_name(self._watch_id)
        if self._own_id:
            Gio.bus_unown_name(self._own_id)
        if self._reg_id:
            self._connection.unregister_object(self._reg_id)
        self._watch_id = self._own_id = self._reg_id = 0
        self._connection = None
        self._name_acquired = False
        self._watcher_present = False
        self.available = False

    # --- registro en el watcher -----------------------------------------

    def _on_name_acquired(self, connection, name):
        self._name_acquired = True
        self._try_register()

    def _on_name_lost(self, connection, name):
        self._name_acquired = False
        self._set_available(False)

    def _on_watcher_appeared(self, connection, name, owner):
        self._watcher_present = True
        self._try_register()

    def _on_watcher_vanished(self, connection, name):
        self._watcher_present = False
        self._set_available(False)

    def _try_register(self):
        # Hace falta tener el nombre propio Y que el watcher exista.
        if not (self._name_acquired and self._watcher_present):
            return
        self._connection.call(
            WATCHER_NAME, WATCHER_PATH, WATCHER_IFACE, "RegisterStatusNotifierItem",
            GLib.Variant("(s)", (self._bus_name,)), None,
            Gio.DBusCallFlags.NONE, 5000, None, self._on_registered,
        )

    def _on_registered(self, connection, result):
        try:
            connection.call_finish(result)
        except GLib.Error as exc:
            print("[rising-today] bandeja: no se pudo registrar el icono: {0}".format(exc.message))
            self._set_available(False)
            return
        self._set_available(True)

    def _set_available(self, value):
        if value == self.available:
            return
        self.available = value
        if self._on_availability is not None:
            self._on_availability(value)

    # --- interfaz org.kde.StatusNotifierItem ----------------------------

    def _on_method_call(self, connection, sender, object_path, interface_name,
                        method_name, parameters, invocation):
        if method_name == "Activate" and self._on_activate is not None:
            try:
                self._on_activate()
            except Exception as exc:  # un error de la app no debe romper el protocolo
                print("[rising-today] bandeja: error en Activate: {0}".format(exc))
        # SecondaryActivate, ContextMenu y Scroll: sin accion por ahora.
        invocation.return_value(None)

    def _on_get_property(self, connection, sender, object_path, interface_name, property_name):
        values = {
            "Category": GLib.Variant("s", "ApplicationStatus"),
            "Id": GLib.Variant("s", self._app_id),
            "Title": GLib.Variant("s", self._title),
            "Status": GLib.Variant("s", "Active"),
            "WindowId": GLib.Variant("u", 0),
            "IconName": GLib.Variant("s", self._icon_name),
            "IconThemePath": GLib.Variant("s", self._icon_theme_path),
            "ItemIsMenu": GLib.Variant("b", False),
        }
        return values.get(property_name)
