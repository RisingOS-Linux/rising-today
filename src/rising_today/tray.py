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
MENU_PATH = "/MenuBar"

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
    <property name="Menu" type="o" access="read"/>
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


_MENU_XML = """
<node>
  <interface name="com.canonical.dbusmenu">
    <property name="Version" type="u" access="read"/>
    <property name="TextDirection" type="s" access="read"/>
    <property name="Status" type="s" access="read"/>
    <property name="IconThemePath" type="as" access="read"/>
    <method name="GetLayout">
      <arg type="i" name="parentId" direction="in"/>
      <arg type="i" name="recursionDepth" direction="in"/>
      <arg type="as" name="propertyNames" direction="in"/>
      <arg type="u" name="revision" direction="out"/>
      <arg type="(ia{sv}av)" name="layout" direction="out"/>
    </method>
    <method name="GetGroupProperties">
      <arg type="ai" name="ids" direction="in"/>
      <arg type="as" name="propertyNames" direction="in"/>
      <arg type="a(ia{sv})" name="properties" direction="out"/>
    </method>
    <method name="GetProperty">
      <arg type="i" name="id" direction="in"/>
      <arg type="s" name="name" direction="in"/>
      <arg type="v" name="value" direction="out"/>
    </method>
    <method name="Event">
      <arg type="i" name="id" direction="in"/>
      <arg type="s" name="eventId" direction="in"/>
      <arg type="v" name="data" direction="in"/>
      <arg type="u" name="timestamp" direction="in"/>
    </method>
    <method name="EventGroup">
      <arg type="a(isvu)" name="events" direction="in"/>
      <arg type="ai" name="idErrors" direction="out"/>
    </method>
    <method name="AboutToShow">
      <arg type="i" name="id" direction="in"/>
      <arg type="b" name="needUpdate" direction="out"/>
    </method>
    <method name="AboutToShowGroup">
      <arg type="ai" name="ids" direction="in"/>
      <arg type="ai" name="updatesNeeded" direction="out"/>
      <arg type="ai" name="idErrors" direction="out"/>
    </method>
    <signal name="ItemsPropertiesUpdated">
      <arg type="a(ia{sv})" name="updatedProps"/>
      <arg type="a(ias)" name="removedProps"/>
    </signal>
    <signal name="LayoutUpdated">
      <arg type="u" name="revision"/>
      <arg type="i" name="parent"/>
    </signal>
    <signal name="ItemActivationRequested">
      <arg type="i" name="id"/>
      <arg type="u" name="timestamp"/>
    </signal>
  </interface>
</node>
"""


class StatusNotifierTray:
    def __init__(self, icon_name, title, icon_theme_path="",
                 on_activate=None, on_availability=None, app_id=None, menu=None):
        self._icon_name = icon_name
        self._app_id = app_id or icon_name
        # menu: lista de (texto, callback); un None entre medio es un separador.
        self._menu_items = list(menu or [])
        self._menu_reg_id = 0
        self._menu_revision = 1
        self._hidden_ids = set()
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
            if self._menu_items:
                menu_node = Gio.DBusNodeInfo.new_for_xml(_MENU_XML)
                self._menu_reg_id = self._connection.register_object(
                    MENU_PATH, menu_node.interfaces[0],
                    self._on_menu_method_call, self._on_menu_get_property, None,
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
        if self._menu_reg_id:
            self._connection.unregister_object(self._menu_reg_id)
        self._watch_id = self._own_id = self._reg_id = self._menu_reg_id = 0
        self._connection = None
        self._name_acquired = False
        self._watcher_present = False
        self.available = False

    def set_item_visible(self, item_id, visible):
        """Muestra u oculta una entrada del menu y avisa a la bandeja."""
        if visible == (item_id not in self._hidden_ids):
            return
        self._hidden_ids.symmetric_difference_update({item_id})
        if self._connection is None or not self._menu_reg_id:
            return
        self._menu_revision += 1
        for signal, value in (
            ("ItemsPropertiesUpdated", GLib.Variant(
                "(a(ia{sv})a(ias))", ([(item_id, self._menu_props(item_id))], []))),
            ("LayoutUpdated", GLib.Variant("(ui)", (self._menu_revision, 0))),
        ):
            self._connection.emit_signal(
                None, MENU_PATH, "com.canonical.dbusmenu", signal, value)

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
        if self._menu_items:
            values["Menu"] = GLib.Variant("o", MENU_PATH)
        return values.get(property_name)

    # --- menu contextual: interfaz com.canonical.dbusmenu ----------------
    # Ids: 0 = raiz, 1..n = las entradas de `menu` en orden (None = separador).

    def _menu_props(self, item_id):
        if item_id == 0:
            return {"children-display": GLib.Variant("s", "submenu")}
        index = item_id - 1
        if not 0 <= index < len(self._menu_items):
            return None
        entry = self._menu_items[index]
        if entry is None:
            return {"type": GLib.Variant("s", "separator")}
        return {
            "label": GLib.Variant("s", entry[0]),
            "enabled": GLib.Variant("b", True),
            "visible": GLib.Variant("b", item_id not in self._hidden_ids),
        }

    def _menu_layout(self):
        children = [
            GLib.Variant("(ia{sv}av)", (i + 1, self._menu_props(i + 1), []))
            for i in range(len(self._menu_items))
        ]
        return (0, self._menu_props(0), children)

    def _menu_dispatch(self, item_id):
        index = item_id - 1
        if 0 <= index < len(self._menu_items) and self._menu_items[index] is not None:
            try:
                self._menu_items[index][1]()
            except Exception as exc:
                print("[rising-today] bandeja: error en el menu: {0}".format(exc))
        return GLib.SOURCE_REMOVE

    def _on_menu_method_call(self, connection, sender, object_path, interface_name,
                             method_name, parameters, invocation):
        if method_name == "GetLayout":
            invocation.return_value(GLib.Variant(
                "(u(ia{sv}av))", (self._menu_revision, self._menu_layout())))
        elif method_name == "GetGroupProperties":
            ids = list(parameters.unpack()[0]) or list(range(len(self._menu_items) + 1))
            props = [(i, self._menu_props(i)) for i in ids if self._menu_props(i) is not None]
            invocation.return_value(GLib.Variant("(a(ia{sv}))", (props,)))
        elif method_name == "GetProperty":
            item_id, name = parameters.unpack()
            props = self._menu_props(item_id) or {}
            if name in props:
                invocation.return_value(GLib.Variant("(v)", (props[name],)))
            else:
                invocation.return_dbus_error(
                    "org.freedesktop.DBus.Error.InvalidArgs", "propiedad inexistente")
        elif method_name == "Event":
            item_id, event_id, _data, _timestamp = parameters.unpack()
            invocation.return_value(None)
            if event_id == "clicked":
                # Se responde primero y la accion corre despues (ej. "Salir").
                GLib.idle_add(self._menu_dispatch, item_id)
        elif method_name == "EventGroup":
            (events,) = parameters.unpack()
            invocation.return_value(GLib.Variant("(ai)", ([],)))
            for item_id, event_id, _data, _timestamp in events:
                if event_id == "clicked":
                    GLib.idle_add(self._menu_dispatch, item_id)
        elif method_name == "AboutToShow":
            invocation.return_value(GLib.Variant("(b)", (False,)))
        elif method_name == "AboutToShowGroup":
            invocation.return_value(GLib.Variant("(aiai)", ([], [])))
        else:
            invocation.return_dbus_error(
                "org.freedesktop.DBus.Error.UnknownMethod", method_name)

    def _on_menu_get_property(self, connection, sender, object_path, interface_name, property_name):
        values = {
            "Version": GLib.Variant("u", 3),
            "TextDirection": GLib.Variant("s", "ltr"),
            "Status": GLib.Variant("s", "normal"),
            "IconThemePath": GLib.Variant("as", []),
        }
        return values.get(property_name)
