import sys

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk

from rising_today.i18n import _
from rising_today.module_manager import ModuleManager
from rising_today.modules.clock import ClockModule
from rising_today.modules.weather import WeatherModule
from rising_today.modules.launchers import LaunchersModule
from rising_today.modules.calendar import CalendarModule
from rising_today.modules.tasks import TasksModule
from rising_today.modules.news import NewsModule
from rising_today.modules.notes import NotesModule
from rising_today.modules.mail import MailModule

# Salta, Argentina — default hasta que haya UI de configuracion de
# ubicacion (etapa siguiente).
DEFAULT_LAT = -24.7859
DEFAULT_LON = -65.4117


class RisingTodayWindow(Gtk.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.set_title(_("Rising Today"))
        self.set_default_size(1100, 650)

        self.manager = ModuleManager()

        root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        root.set_margin_top(12)
        root.set_margin_bottom(12)
        root.set_margin_start(12)
        root.set_margin_end(12)
        self.set_child(root)

        self.col1 = self._build_column(_("Ahora"))
        self.col2 = self._build_column(_("Agenda"))
        self.col3 = self._build_column(_("Noticias"))
        self.col4 = self._build_column(_("Notas y correo"))
        for col in (self.col1, self.col2, self.col3, self.col4):
            root.append(col)

        self._build_widgets()
        self._register_modules()

        self.connect("close-request", self._on_close_request)
        self.manager.start_all()

    def _build_column(self, title):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_hexpand(True)
        label = Gtk.Label(label=title)
        label.add_css_class("title-4")
        box.append(label)
        return box

    def _build_widgets(self):
        # Columna 1
        self.clock_label = Gtk.Label(label="--:--")
        self.date_label = Gtk.Label(label="")
        self.weather_label = Gtk.Label(label=_("Cargando clima..."))
        self.weather_label.set_wrap(True)
        self.launchers_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        for w in (self.clock_label, self.date_label, self.weather_label, self.launchers_box):
            self.col1.append(w)

        # Columna 2 (placeholders — pendiente de auth OAuth)
        self.calendar_label = Gtk.Label(label=_("Cargando citas..."))
        self.tasks_label = Gtk.Label(label=_("Cargando tareas..."))
        for w in (self.calendar_label, self.tasks_label):
            self.col2.append(w)

        # Columna 3
        self.news_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.col3.append(self.news_box)

        # Columna 4
        self.notes_view = Gtk.TextView()
        self.notes_view.set_vexpand(True)
        self.mail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.col4.append(self.notes_view)
        self.col4.append(self.mail_box)

    def _register_modules(self):
        self.manager.register(ClockModule, self._render_clock)
        self.manager.register(
            WeatherModule, self._render_weather,
            latitude=DEFAULT_LAT, longitude=DEFAULT_LON,
        )
        self.manager.register(CalendarModule, self._render_calendar)
        self.manager.register(TasksModule, self._render_tasks)
        self.manager.register(NewsModule, self._render_news)
        self.manager.register(MailModule, self._render_mail)

        self.launchers_module = LaunchersModule(
            on_update=lambda m, d: self._render_launchers(d)
        )
        self.launchers_module.start()

        self.notes_module = NotesModule(
            on_update=lambda m, d: self.notes_view.get_buffer().set_text(d)
        )
        self.notes_module.start()

    def _render_clock(self, data):
        self.clock_label.set_label(data["time"])
        self.date_label.set_label(data["date"])

    def _render_weather(self, data):
        temp = data.get("temperature")
        msg = data.get("message", "")
        if temp is not None:
            self.weather_label.set_label("{0}\u00b0C \u2014 {1}".format(temp, msg))
        else:
            self.weather_label.set_label(msg)

    def _render_calendar(self, data):
        self.calendar_label.set_label(data.get("message", ""))

    def _render_tasks(self, data):
        self.tasks_label.set_label(data.get("message", ""))

    def _render_mail(self, data):
        pass  # TODO proxima sesion: capa de auth + lista de mensajes

    def _clear_box(self, box):
        child = box.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            box.remove(child)
            child = nxt

    def _render_news(self, data):
        self._clear_box(self.news_box)
        for entry in data:
            self.news_box.append(Gtk.Label(label=entry["title"], wrap=True, xalign=0))

    def _render_launchers(self, data):
        self._clear_box(self.launchers_box)
        for entry in data:
            self.launchers_box.append(Gtk.Label(label=entry["label"], xalign=0))

    def _on_close_request(self, *args):
        self.manager.stop_all()
        self.launchers_module.stop()
        self.notes_module.stop()
        # Unica garantia real de liberar memoria (ver lecciones de
        # arquitectura): terminar el proceso completo, no confiar en
        # destroy() de GTK4.
        sys.exit(0)
        return False
