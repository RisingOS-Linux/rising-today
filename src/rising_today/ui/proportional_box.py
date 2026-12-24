"""
ProportionalBox: reparte el ancho entre sus hijos segun pesos fijos (ej.
3:4:3), sin depender del contenido de cada columna y respetando el ancho
minimo de cada una. En modo compacto apila los hijos en vertical, cada uno a
su alto natural.

GTK4 puro, sin libadwaita. No usa tick callbacks ni polling.
"""

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gtk, Gdk


def distribute_widths(available, weights, mins, spacing):
    """
    Reparte `available` px entre columnas segun `weights`, con `spacing` px
    entre ellas y sin bajar de `mins[i]` en ninguna. Devuelve anchos enteros
    que suman exactamente el espacio disponible cuando alcanza.
    """
    n = len(mins)
    remaining = max(0, available - spacing * (n - 1))
    widths = [0] * n
    free = list(range(n))
    while free:
        total = sum(weights[i] for i in free)
        pinned = next(
            (i for i in free if remaining * weights[i] / total < mins[i]), None
        )
        if pinned is None:
            break
        widths[pinned] = mins[pinned]
        remaining -= mins[pinned]
        free.remove(pinned)
    if free:
        total = sum(weights[i] for i in free)
        used = 0
        for i in free[:-1]:
            widths[i] = int(remaining * weights[i] / total)
            used += widths[i]
        widths[free[-1]] = remaining - used
    return widths


class ProportionalBox(Gtk.Widget):
    __gtype_name__ = "RisingTodayProportionalBox"

    def __init__(self, weights=(1, 1, 1), spacing=12):
        super().__init__()
        self._weights = tuple(weights)
        self._spacing = spacing
        self._compact = False
        self._children = []

    def do_get_request_mode(self):
        # Sin esto GTK mide el alto ignorando el ancho y el scroll queda corto
        return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH

    def append(self, child):
        child.set_parent(self)
        self._children.append(child)
        self.queue_resize()

    def set_compact(self, compact):
        compact = bool(compact)
        if compact != self._compact:
            self._compact = compact
            self.queue_resize()

    def do_dispose(self):
        for child in self._children:
            child.unparent()
        self._children = []
        Gtk.Widget.do_dispose(self)

    def _active(self):
        return [c for c in self._children if c.should_layout()]

    def _weight(self, i):
        return self._weights[i] if i < len(self._weights) and self._weights[i] > 0 else 1

    def _widths(self, available, children):
        n = len(children)
        mins = [c.measure(Gtk.Orientation.HORIZONTAL, -1)[0] for c in children]
        weights = [self._weight(i) for i in range(n)]
        return distribute_widths(available, weights, mins, self._spacing)

    def do_measure(self, orientation, for_size):
        children = self._active()
        if not children:
            return 0, 0, -1, -1
        spacing_total = self._spacing * (len(children) - 1)

        if orientation == Gtk.Orientation.HORIZONTAL:
            sizes = [c.measure(orientation, -1) for c in children]
            if self._compact:
                return max(s[0] for s in sizes), max(s[1] for s in sizes), -1, -1
            min_w = sum(s[0] for s in sizes) + spacing_total
            nat_w = sum(s[1] for s in sizes) + spacing_total
            return min_w, max(min_w, nat_w), -1, -1

        if self._compact:
            # Se informa el alto natural como minimo para que el scroll
            # conozca la altura completa del contenido apilado.
            heights = [c.measure(orientation, for_size)[1] for c in children]
            total = sum(heights) + spacing_total
            return total, total, -1, -1

        if for_size >= 0:
            widths = self._widths(for_size, children)
            sizes = [c.measure(orientation, w) for c, w in zip(children, widths)]
        else:
            sizes = [c.measure(orientation, -1) for c in children]
        return max(s[0] for s in sizes), max(s[1] for s in sizes), -1, -1

    def do_size_allocate(self, width, height, baseline):
        children = self._active()
        if not children:
            return
        if self._compact:
            y = 0
            for child in children:
                h = child.measure(Gtk.Orientation.VERTICAL, width)[1]
                self._place(child, 0, y, width, h)
                y += h + self._spacing
            return
        x = 0
        for child, w in zip(children, self._widths(width, children)):
            self._place(child, x, 0, w, height)
            x += w + self._spacing

    @staticmethod
    def _place(child, x, y, w, h):
        rect = Gdk.Rectangle()
        rect.x = x
        rect.y = y
        rect.width = w
        rect.height = h
        child.size_allocate(rect, -1)
