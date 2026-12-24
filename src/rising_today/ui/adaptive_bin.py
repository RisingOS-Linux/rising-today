"""
AdaptiveBin: contenedor de un solo hijo que
  - limita el ancho del hijo (max_width) y lo centra (pantallas ultra wide);
  - emite la senal "compact-changed" cuando el ancho disponible cruza el
    umbral compact_below (pantallas chicas / ventana angosta).

Es el equivalente minimo de AdwClamp + un breakpoint, sin depender de
libadwaita. No usa tick callbacks ni polling: reacciona solo cuando GTK le
reparte el ancho.
"""

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gtk, Gdk, GObject, GLib


class AdaptiveBin(Gtk.Widget):
    __gtype_name__ = "RisingTodayAdaptiveBin"
    __gsignals__ = {
        "compact-changed": (GObject.SignalFlags.RUN_FIRST, None, (bool,)),
    }

    def __init__(self, max_width=1920, compact_below=1000):
        super().__init__()
        self._max_width = max_width
        self._compact_below = compact_below
        self._child = None
        self._compact = None  # desconocido hasta la primera asignacion
        self._notify_pending = False

    def do_get_request_mode(self):
        # Sin esto GTK mide el alto ignorando el ancho y el scroll queda corto
        return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH

    def set_child(self, child):
        if self._child is not None:
            self._child.unparent()
        self._child = child
        if child is not None:
            child.set_parent(self)

    def do_dispose(self):
        if self._child is not None:
            self._child.unparent()
            self._child = None
        Gtk.Widget.do_dispose(self)

    def do_measure(self, orientation, for_size):
        child = self._child
        if child is None or not child.should_layout():
            return 0, 0, -1, -1
        if orientation == Gtk.Orientation.HORIZONTAL:
            c_min, c_nat, _, _ = child.measure(orientation, for_size)
            return c_min, max(c_min, min(c_nat, self._max_width)), -1, -1
        if for_size >= 0:
            c_min_w = child.measure(Gtk.Orientation.HORIZONTAL, -1)[0]
            for_size = min(for_size, max(self._max_width, c_min_w))
        c_min, c_nat, _, _ = child.measure(orientation, for_size)
        return c_min, c_nat, -1, -1

    def do_size_allocate(self, width, height, baseline):
        child = self._child
        if child is None or not child.should_layout():
            return
        c_min_w = child.measure(Gtk.Orientation.HORIZONTAL, -1)[0]
        child_w = max(min(width, max(self._max_width, c_min_w)), c_min_w)
        rect = Gdk.Rectangle()
        rect.x = (width - child_w) // 2
        rect.y = 0
        rect.width = child_w
        rect.height = height
        child.size_allocate(rect, -1)
        self._update_compact(width)

    def _update_compact(self, width):
        compact = width < self._compact_below
        if compact == self._compact:
            return
        self._compact = compact
        # No tocar widgets en medio de una asignacion: avisar en idle.
        if not self._notify_pending:
            self._notify_pending = True
            GLib.idle_add(self._emit_compact)

    def _emit_compact(self):
        self._notify_pending = False
        self.emit("compact-changed", bool(self._compact))
        return GLib.SOURCE_REMOVE
