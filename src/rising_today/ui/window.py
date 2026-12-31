import os
import sys
import threading
import webbrowser

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib, Gdk, Pango

from rising_today.i18n import _
from rising_today.auth.google_auth import GoogleAuthProvider
from rising_today.paths import ASSETS_DIR
from rising_today.module_manager import ModuleManager
from rising_today.modules.clock import ClockModule
from rising_today.modules.weather import WeatherModule
from rising_today.location import geocode_city, save_location
from rising_today.modules.launchers import LaunchersModule
from rising_today.modules.calendar import CalendarModule
from rising_today.modules.tasks import TasksModule
from rising_today.modules.news import NewsModule, FeedValidationError
from rising_today.modules.notes import NotesModule
from rising_today.modules.mail import MailModule
from rising_today.api.google_mail import thread_url
from rising_today.mail_client import launch_mail_client
from rising_today.ui.imap_dialog import show_imap_dialog
from rising_today.desktop_apps import list_installed_apps, launch_app
from rising_today.ui.adaptive_bin import AdaptiveBin
from rising_today.ui.proportional_box import ProportionalBox

# Layout adaptable, segun el ancho de la ventana (px logicos). Se pueden
# sobreescribir por entorno para probar pantallas que no se tienen a mano:
#   RISING_TODAY_MAX_WIDTH=1200       -> simula ultra wide (contenido centrado)
#   RISING_TODAY_COMPACT_BELOW=2000   -> simula pantalla chica (1 columna)
CONTENT_MAX_WIDTH = int(os.environ.get("RISING_TODAY_MAX_WIDTH", "1920"))
COMPACT_BELOW = int(os.environ.get("RISING_TODAY_COMPACT_BELOW", "1000"))
# Reparto del ancho entre las tres columnas (izquierda : centro : derecha).
COLUMN_WEIGHTS = (3, 4, 3)



class RisingTodayWindow(Gtk.ApplicationWindow):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._load_css()
        self.set_title(_("Rising Today"))
        self.set_default_size(1100, 650)
        # Ventana principal tipo overlay: sin barra de titulo y con fondo
        # transparente (ver window.rt-main en style.css). Los dialogos
        # siguen siendo ventanas normales y opacas.
        self.set_decorated(False)
        # Sin bordes no se puede mover ni redimensionar: ocupa el area util
        # (en Sway ademas manda la regla de assets/sway).
        self.maximize()
        self.add_css_class("rt-main")

        self.manager = ModuleManager()

        root = ProportionalBox(COLUMN_WEIGHTS, spacing=12)
        root.add_css_class("rt-root")
        root.set_margin_top(12)
        root.set_margin_bottom(12)
        root.set_margin_start(12)
        root.set_margin_end(12)
        # Scroll vertical: la altura minima de la ventana no depende del
        # contenido (noticias, correos). Sin esto, en modo flotante la
        # ventana crecia hasta salirse de la pantalla. Sin scroll horizontal.
        scroller = Gtk.ScrolledWindow()
        scroller.add_css_class("rt-scroll")
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        # Contenedor adaptable: centra el contenido con ancho maximo en
        # pantallas ultra wide y avisa cuando el ancho es compacto.
        self.adaptive = AdaptiveBin(CONTENT_MAX_WIDTH, COMPACT_BELOW)
        self.adaptive.set_child(root)
        self.adaptive.connect("compact-changed", self._on_width_class_changed)
        scroller.set_child(self.adaptive)
        self.set_child(scroller)

        self.card_now = self._build_column(_("Ahora"), "alarm-symbolic")
        self.card_weather = self._build_column(_("Clima"), "weather-clear-symbolic")
        self.card_agenda = self._build_column(_("Mi agenda"), "x-office-calendar-symbolic")
        self.card_launchers = self._build_column(_("Mis aplicaciones favoritas"), "view-grid-symbolic")
        self.card_news = self._build_column(_("Noticias"), "application-rss+xml-symbolic")
        self.card_mail = self._build_column(_("Correo"), "mail-unread-symbolic")
        self.card_notes = self._build_column(_("Notas personales"), "text-editor-symbolic")

        for card in (
            self.card_now, self.card_weather, self.card_agenda, self.card_launchers,
            self.card_news, self.card_mail, self.card_notes,
        ):
            # Tarjetas al alto de su contenido (no se estiran): el espacio
            # sobrante queda libre y deja ver el escritorio, como en los mockups.
            card.set_vexpand(False)

        col1 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        col1.set_hexpand(False)
        col1.set_vexpand(True)
        col1.set_size_request(300, -1)
        # Fila superior: "Ahora" y "Clima" lado a lado, del mismo alto.
        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        top_row.set_homogeneous(True)
        top_row.append(self.card_now)
        top_row.append(self.card_weather)

        # Espaciador que empuja "Mis aplicaciones favoritas" al borde inferior.
        col1_spacer = Gtk.Box()
        col1_spacer.set_vexpand(True)

        col1.append(top_row)
        col1.append(self.card_agenda)
        col1.append(col1_spacer)
        col1.append(self.card_launchers)

        col2 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        col2.set_hexpand(True)
        col2.set_vexpand(True)
        col2.append(self.card_news)

        col3 = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        col3.set_hexpand(True)
        col3.set_vexpand(True)
        col3.append(self.card_mail)
        col3.append(self.card_notes)

        for col in (col1, col2, col3):
            root.append(col)
        self._root = root
        self._col1 = col1
        self._col3 = col3

        self._build_widgets()
        self._register_modules()

        self.connect("close-request", self._on_close_request)
        # Escape oculta el panel cuando vive en la bandeja.
        key_controller = Gtk.EventControllerKey()
        key_controller.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_controller)
        self.manager.start_all()

    def _on_width_class_changed(self, _adaptive, compact):
        """
        Ventana angosta / pantalla chica (compact): las tres columnas se
        apilan en una sola. Ancho normal: tres columnas lado a lado.
        """
        if getattr(self, "_root", None) is None:
            return
        self._root.set_compact(compact)
        # En modo compacto "Mis aplicaciones favoritas" va al final de la
        # pila; en ancho normal vuelve al pie de la primera columna.
        launchers = self.card_launchers
        target = self._col3 if compact else self._col1
        parent = launchers.get_parent()
        if parent is not target:
            if parent is not None:
                parent.remove(launchers)
            target.append(launchers)

    def _load_css(self):
        """
        Carga assets/style.css con prioridad USER (igual que ~/.config/gtk-4.0/gtk.css, por donde
        el tema del sistema pinta GTK4; con APPLICATION el tema le ganaba, ej.
        el fondo de .background) -- da el look de
        tablero/tarjetas independientemente del tema GTK que tenga el
        sistema. Si el archivo no existe o falla el parseo, se degrada
        con gracia (la app sigue funcionando con el tema default).
        """
        css_path = os.path.join(ASSETS_DIR, "style.css")
        if not os.path.isfile(css_path):
            return
        provider = Gtk.CssProvider()
        try:
            provider.load_from_path(css_path)
        except GLib.Error:
            return
        display = Gdk.Display.get_default()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER
            )

    def _build_column(self, title, icon_name):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.set_hexpand(True)
        box.add_css_class("rt-card")

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        header.add_css_class("rt-card-header-row")
        icon = Gtk.Image.new_from_icon_name(icon_name)
        icon.add_css_class("rt-card-header-icon")
        header.append(icon)
        title_label = Gtk.Label(label=title)
        title_label.add_css_class("rt-card-header")
        header.append(title_label)
        box.append(header)

        return box

    def _build_widgets(self):
        # Tarjeta "Ahora"
        self.clock_label = Gtk.Label(label="--:--")
        self.clock_label.add_css_class("rt-clock")
        self.date_label = Gtk.Label(label="")
        self.date_label.add_css_class("rt-date")
        # Hora y fecha centradas en el alto que sobra (la tarjeta iguala a Clima)
        clock_group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        clock_group.set_vexpand(True)
        clock_group.set_valign(Gtk.Align.CENTER)
        for w in (self.clock_label, self.date_label):
            clock_group.append(w)
        self.card_now.append(clock_group)
        # Que el vexpand de adentro no estire la fila ni mueva las de abajo
        self.card_now.set_vexpand(False)

        # Tarjeta "Clima"
        self.weather_label = Gtk.Label(label=_("Cargando clima..."))
        self.weather_label.set_wrap(True)
        self.weather_label.set_justify(Gtk.Justification.CENTER)
        self.weather_label.add_css_class("rt-weather-message")
        self.weather_city_label = Gtk.Label(label="")
        self.weather_city_label.add_css_class("rt-secondary-text")
        self.weather_icon = Gtk.Image()
        self.weather_icon.set_pixel_size(48)
        self.weather_icon.add_css_class("rt-weather-icon")
        self.weather_temp_label = Gtk.Label(label="")
        self.weather_temp_label.add_css_class("rt-temperature")
        self.weather_now_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.weather_now_row.set_halign(Gtk.Align.CENTER)
        self.weather_now_row.append(self.weather_icon)
        self.weather_now_row.append(self.weather_temp_label)
        self.weather_condition_label = Gtk.Label(label="", wrap=True)
        self.weather_condition_label.add_css_class("rt-body-text")
        self.weather_details_label = Gtk.Label(label="", wrap=True)
        self.weather_sun_label = Gtk.Label(label="", wrap=True)
        for w in (self.weather_details_label, self.weather_sun_label):
            w.set_justify(Gtk.Justification.CENTER)
            w.add_css_class("rt-secondary-text")
        for w in (
            self.weather_city_label,
            self.weather_now_row,
            self.weather_condition_label,
            self.weather_details_label,
            self.weather_sun_label,
        ):
            w.set_visible(False)
            self.card_weather.append(w)
        self.change_location_button = Gtk.Button(label=_("Cambiar ubicación"))
        self.change_location_button.connect("clicked", self._on_change_location_clicked)
        self.weather_stale_label = Gtk.Label(label=_("No se pudo actualizar, reintentando..."))
        self.weather_stale_label.set_wrap(True)
        self.weather_stale_label.add_css_class("rt-secondary-text")
        self.weather_stale_label.set_visible(False)
        for w in (self.weather_label, self.weather_stale_label, self.change_location_button):
            self.card_weather.append(w)

        # Tarjeta "Mis aplicaciones favoritas" (lanzadores)
        self.launchers_box = Gtk.FlowBox()
        self.launchers_box.set_selection_mode(Gtk.SelectionMode.NONE)
        self.launchers_box.set_max_children_per_line(6)
        self.launchers_box.set_row_spacing(8)
        self.launchers_box.set_column_spacing(8)
        self.add_launcher_button = Gtk.Button(label=_("+ Agregar lanzador"))
        self.add_launcher_button.connect("clicked", self._on_add_launcher_clicked)
        for w in (self.launchers_box, self.add_launcher_button):
            self.card_launchers.append(w)

        # Tarjeta "Mi agenda" (calendario + tareas)
        self.calendar_label = Gtk.Label(label=_("Cargando citas..."))
        self.calendar_label.set_wrap(True)
        self.calendar_events_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.google_connect_button = Gtk.Button(label=_("Conectar Google"))
        self.google_connect_button.connect("clicked", self._on_connect_google_clicked)
        # Oculto hasta saber que de verdad no hay sesion (ver _render_calendar):
        # antes del primer resultado no debe parecer una cuenta desconectada.
        self.google_connect_button.set_visible(False)
        self.tasks_subtitle = Gtk.Label(label=_("Mis tareas"), xalign=0)
        self.tasks_subtitle.add_css_class("rt-section-subtitle")
        self.tasks_label = Gtk.Label(label=_("Cargando tareas..."))
        self.tasks_label.set_wrap(True)
        self.tasks_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        for w in (
            self.calendar_label,
            self.calendar_events_box,
            self.google_connect_button,
            self.tasks_subtitle,
            self.tasks_label,
            self.tasks_box,
        ):
            self.card_agenda.append(w)

        # Tarjeta "Noticias"
        self.news_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.manage_feeds_button = Gtk.Button(label=_("Fuentes RSS"))
        self.manage_feeds_button.connect("clicked", self._on_manage_feeds_clicked)
        self.card_news.append(self.news_box)
        self.card_news.append(self.manage_feeds_button)

        # Tarjeta "Correo"
        self.mail_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.mail_connect_button = Gtk.Button(label=_("Conectar Google"))
        self.mail_connect_button.connect("clicked", self._on_connect_google_clicked)
        # Oculto hasta saber que de verdad no hay sesion (ver _render_mail):
        # antes del primer resultado no debe parecer una cuenta desconectada.
        self.mail_connect_button.set_visible(False)
        self.mail_box.append(Gtk.Label(label=_("Cargando correo..."), xalign=0))
        self.mail_open_client_button = Gtk.Button(label=_("Abrir cliente de correo"))
        self.mail_open_client_button.connect("clicked", self._on_open_mail_client_clicked)
        self.mail_status_label = Gtk.Label(label="")
        self.mail_status_label.set_wrap(True)
        self.mail_header_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.card_mail.append(self.mail_header_box)
        mail_scrolled = Gtk.ScrolledWindow()
        mail_scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        mail_scrolled.set_min_content_height(260)
        mail_scrolled.set_max_content_height(520)
        mail_scrolled.set_propagate_natural_height(True)
        mail_scrolled.set_child(self.mail_box)
        self.card_mail.append(mail_scrolled)
        self.card_mail.append(self.mail_connect_button)
        self.card_mail.append(self.mail_open_client_button)
        self.mail_imap_button = Gtk.Button(label=_("Cuenta IMAP"))
        self.mail_imap_button.connect("clicked", self._on_imap_account_clicked)
        self.card_mail.append(self.mail_imap_button)
        self.card_mail.append(self.mail_status_label)

        # Tarjeta "Notas personales"
        self.notes_entry = Gtk.Entry()
        self.notes_entry.set_placeholder_text(_("Nueva nota..."))
        self.notes_entry.set_hexpand(True)
        self.notes_entry.connect("activate", self._on_add_note_clicked)
        self.add_note_button = Gtk.Button(label="+")
        self.add_note_button.add_css_class("rt-accent-button")
        self.add_note_button.connect("clicked", self._on_add_note_clicked)
        notes_entry_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        notes_entry_row.append(self.notes_entry)
        notes_entry_row.append(self.add_note_button)

        self.notes_stack_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        notes_scrolled = Gtk.ScrolledWindow()
        notes_scrolled.set_min_content_height(140)
        notes_scrolled.set_max_content_height(220)
        notes_scrolled.set_child(self.notes_stack_box)
        self.card_notes.append(notes_entry_row)
        self.card_notes.append(notes_scrolled)

    def _register_modules(self):
        self.manager.register(ClockModule, self._render_clock)
        self.weather_module = self.manager.register(WeatherModule, self._render_weather)
        self.calendar_module = self.manager.register(CalendarModule, self._render_calendar)
        self.tasks_module = self.manager.register(TasksModule, self._render_tasks)
        self.news_module = self.manager.register(NewsModule, self._render_news)
        self.mail_module = self.manager.register(MailModule, self._render_mail)

        self.launchers_module = LaunchersModule(
            on_update=lambda m, d: self._render_launchers(d)
        )
        self.launchers_module.start()

        self.notes_module = NotesModule(on_update=lambda m, d: self._render_notes(d))
        self.notes_module.start()

    def _render_clock(self, data):
        self.clock_label.set_label(data["time"])
        self.date_label.set_label(data["date"])

    def _render_weather(self, data):
        self.weather_stale_label.set_visible(bool(data.get("stale")))
        temp = data.get("temperature")
        city = data.get("city", "")
        icon = data.get("icon")
        condition = data.get("condition", "")
        self.weather_label.set_label(data.get("message", ""))
        self.weather_city_label.set_label(city)
        self.weather_city_label.set_visible(temp is not None and bool(city))
        self.weather_now_row.set_visible(temp is not None)
        self.weather_condition_label.set_label(condition)
        self.weather_condition_label.set_visible(temp is not None and bool(condition))
        self.weather_icon.set_visible(bool(icon))
        if icon:
            self.weather_icon.set_from_icon_name(icon)
        for key, label in (("details", self.weather_details_label), ("sun", self.weather_sun_label)):
            label.set_label(data.get(key, ""))
            label.set_visible(temp is not None and bool(data.get(key)))
        if temp is not None:
            self.weather_temp_label.set_label("{0}\u00b0".format(round(temp)))

    def _on_change_location_clicked(self, button):
        dialog = Gtk.Window(transient_for=self, modal=True)
        dialog.set_title(_("Cambiar ubicación"))
        dialog.set_default_size(400, 400)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.set_margin_top(12)
        root.set_margin_bottom(12)
        root.set_margin_start(12)
        root.set_margin_end(12)
        dialog.set_child(root)

        entry = Gtk.Entry()
        entry.set_placeholder_text(_("Nombre de tu ciudad..."))
        entry.set_hexpand(True)
        search_button = Gtk.Button(label=_("Buscar"))
        entry_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        entry_row.append(entry)
        entry_row.append(search_button)
        root.append(entry_row)

        results_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_child(results_box)
        root.append(scrolled)

        status_label = Gtk.Label(label="")
        status_label.set_wrap(True)
        root.append(status_label)

        def on_search_clicked(_button):
            query = entry.get_text().strip()
            if not query:
                return
            search_button.set_sensitive(False)
            search_button.set_label(_("Buscando..."))
            status_label.set_label("")
            threading.Thread(
                target=self._geocode_thread,
                args=(query, search_button, results_box, status_label, dialog),
                daemon=True,
            ).start()

        search_button.connect("clicked", on_search_clicked)
        dialog.present()

    def _geocode_thread(self, query, search_button, results_box, status_label, dialog):
        results = geocode_city(query)
        GLib.idle_add(
            self._on_geocode_results, results, search_button, results_box, status_label, dialog
        )

    def _on_geocode_results(self, results, search_button, results_box, status_label, dialog):
        search_button.set_sensitive(True)
        search_button.set_label(_("Buscar"))
        self._clear_box(results_box)

        if not results:
            status_label.set_label(_("No se encontraron resultados."))
            return

        for result in results:
            label_text = result["name"]
            if result.get("admin1"):
                label_text += ", {0}".format(result["admin1"])
            if result.get("country"):
                label_text += " ({0})".format(result["country"])
            row_button = Gtk.Button(label=label_text)
            row_button.connect("clicked", self._make_select_location_handler(result, dialog))
            results_box.append(row_button)

    def _make_select_location_handler(self, result, dialog):
        def _handler(button):
            save_location(result["lat"], result["lon"], result["name"])
            self.weather_module.refresh_now()
            dialog.close()
        return _handler

    def _render_calendar(self, data):
        self.get_application().set_google_connected(bool(data.get("configured")))
        self._clear_box(self.calendar_events_box)
        self.calendar_label.set_visible(True)

        if not data.get("configured"):
            self.google_connect_button.set_visible(True)
            self.calendar_label.set_label(data.get("message", ""))
            return

        self.google_connect_button.set_visible(False)
        if data.get("stale"):
            # Fallo temporal: se siguen mostrando las ultimas citas conocidas.
            note = Gtk.Label(label=_("No se pudo actualizar, reintentando..."), xalign=0)
            note.add_css_class("rt-secondary-text")
            self.calendar_events_box.append(note)
        events = data.get("events", [])
        if not events:
            self.calendar_label.set_label(data.get("message") or _("Sin citas para hoy."))
            return

        self.calendar_label.set_visible(False)
        for event in events:
            self.calendar_events_box.append(self._build_event_row(event))

    _event_color_classes = set()

    def _event_color_class(self, color):
        """Clase CSS para un color "#rrggbb" (GTK4 no tiene estilo por widget)."""
        if not color:
            return None
        name = "rt-c-" + color[1:].lower()
        if name not in self._event_color_classes:
            provider = Gtk.CssProvider()
            provider.load_from_string(
                ".rt-event.{0} {{ border-left-color: {1}; }}".format(name, color)
            )
            Gtk.StyleContext.add_provider_for_display(
                Gdk.Display.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_USER + 1
            )
            self._event_color_classes.add(name)
        return name

    def _build_event_row(self, event):
        row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        row.add_css_class("rt-event")
        color_class = self._event_color_class(event.get("color"))
        if color_class:
            row.add_css_class(color_class)
        if event["all_day"]:
            when = _("Todo el día")
        elif event.get("end"):
            when = "{0} \u2013 {1}".format(event["start"], event["end"])
        else:
            when = event["start"]
        time_label = Gtk.Label(label=when, xalign=0)
        time_label.add_css_class("rt-secondary-text")
        row.append(time_label)
        title = Gtk.Label(label=event["summary"], wrap=True, xalign=0)
        title.add_css_class("rt-body-text")
        row.append(title)
        if event.get("location"):
            place = Gtk.Label(label=event["location"], xalign=0)
            place.set_ellipsize(Pango.EllipsizeMode.END)
            place.set_max_width_chars(30)
            place.add_css_class("rt-secondary-text")
            row.append(place)
        return row

    def _render_tasks(self, data):
        self._clear_box(self.tasks_box)

        if not data.get("configured"):
            self.tasks_label.set_label(data.get("message", ""))
            return

        if data.get("stale"):
            note = Gtk.Label(label=_("No se pudo actualizar, reintentando..."), xalign=0)
            note.add_css_class("rt-secondary-text")
            self.tasks_box.append(note)
        tasks = data.get("tasks", [])
        if not tasks:
            self.tasks_label.set_label(data.get("message") or _("Sin tareas para hoy."))
            return

        self.tasks_label.set_label("")
        for task in tasks:
            text = "\u2022 " + task["title"]
            if task.get("notes"):
                text += "\n   {0}".format(task["notes"])
            self.tasks_box.append(Gtk.Label(label=text, wrap=True, xalign=0))

    def _render_mail(self, data):
        self._clear_box(self.mail_header_box)
        self._clear_box(self.mail_box)
        self.mail_connect_button.set_visible(not data.get("google"))

        if not data.get("configured"):
            self.mail_box.append(Gtk.Label(label=data.get("message", ""), wrap=True, xalign=0))
            return

        messages = []
        for section in data["sections"]:
            self._render_mail_status(section)
            messages.extend((section["title"], msg) for msg in section["messages"])

        messages.sort(key=lambda item: item[1].get("received", 0), reverse=True)
        for source, msg in messages:
            self._render_mail_row(source, msg)

    def _render_mail_status(self, section):
        """Una linea fija por cuenta: conteo o aviso, y si esta desactualizada."""
        status = section.get("summary") or section.get("message")
        if status:
            label = Gtk.Label(label="{0}: {1}".format(section["title"], status),
                              wrap=True, xalign=0)
            label.add_css_class("rt-mail-summary")
            self.mail_header_box.append(label)
        if section.get("stale"):
            text = "{0}: {1}".format(section["title"], _("No se pudo actualizar, reintentando..."))
            note = Gtk.Label(label=text, wrap=True, xalign=0)
            note.add_css_class("rt-secondary-text")
            self.mail_header_box.append(note)

    def _render_mail_row(self, source, msg):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        origin = Gtk.Label(label=source, xalign=0)
        origin.add_css_class("caption")
        origin.add_css_class("rt-secondary-text")
        box.append(origin)

        label_text = "{0}\n{1} \u2014 {2}".format(msg["subject"], msg["sender"], msg["time"])
        label = Gtk.Label(label=label_text, wrap=True, xalign=0)
        if msg.get("unread"):
            label.add_css_class("rt-unread")
        box.append(label)

        button = Gtk.Button()
        button.add_css_class("rt-list-row")
        button.set_child(box)
        button.connect("clicked", self._make_mail_click_handler(msg))
        self.mail_box.append(button)

    def _make_mail_click_handler(self, msg):
        # Primero el cliente de correo del sistema; si no hay, el webmail.
        # Rising Today nunca muestra el cuerpo del correo.
        url = thread_url(msg["thread_id"]) if "thread_id" in msg else msg.get("webmail")

        def _handler(button):
            if launch_mail_client():
                self.mail_status_label.set_label("")
            elif url:
                webbrowser.open(url)
            else:
                self.mail_status_label.set_label(
                    _("No hay un cliente de correo ni un webmail configurado.")
                )
        return _handler

    def _on_open_mail_client_clicked(self, button):
        # Solo lanza el cliente de correo default del sistema (ej.
        # Thunderbird) en su estado normal de arranque -- no hay forma
        # portable de abrir un correo puntual en un cliente generico.
        if launch_mail_client():
            self.mail_status_label.set_label("")
        else:
            self.mail_status_label.set_label(
                _("No se encontró un cliente de correo instalado/configurado.")
            )

    def _clear_box(self, box):
        child = box.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            box.remove(child)
            child = nxt

    def _render_news(self, data):
        self._clear_box(self.news_box)
        if data.get("stale"):
            note = Gtk.Label(label=_("No se pudo actualizar, reintentando..."), wrap=True, xalign=0)
            note.add_css_class("rt-secondary-text")
            self.news_box.append(note)
        entries = data.get("items", [])
        if not entries:
            message = data.get("message") or _("Sin noticias por ahora.")
            self.news_box.append(Gtk.Label(label=message, wrap=True, xalign=0))
            return

        for entry in entries:
            button = Gtk.Button()
            button.add_css_class("rt-list-row")
            label = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            if entry.get("source"):
                source = Gtk.Label(label=entry["source"], xalign=0)
                source.set_ellipsize(Pango.EllipsizeMode.END)
                source.add_css_class("rt-secondary-text")
                label.append(source)
            title = Gtk.Label(label=entry["title"], wrap=True, xalign=0)
            title.add_css_class("rt-body-text")
            label.append(title)
            if entry.get("summary"):
                summary = Gtk.Label(label=entry["summary"], wrap=True, xalign=0)
                summary.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
                summary.set_lines(2)
                summary.set_ellipsize(Pango.EllipsizeMode.END)
                summary.set_max_width_chars(40)
                summary.add_css_class("rt-secondary-text")
                label.append(summary)
            button.set_child(label)
            if entry.get("link"):
                button.connect("clicked", self._make_news_click_handler(entry["link"]))
            else:
                button.set_sensitive(False)
            self.news_box.append(button)

    def _make_news_click_handler(self, link):
        def _handler(button):
            webbrowser.open(link)
        return _handler

    def _on_imap_account_clicked(self, button):
        show_imap_dialog(self, lambda: self.mail_module.refresh_now())

    def _on_manage_feeds_clicked(self, button):
        dialog = Gtk.Window(transient_for=self, modal=True)
        dialog.set_title(_("Fuentes RSS"))
        dialog.set_default_size(420, 420)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.set_margin_top(12)
        root.set_margin_bottom(12)
        root.set_margin_start(12)
        root.set_margin_end(12)
        dialog.set_child(root)

        root.append(Gtk.Label(label=_("Fuentes actuales:"), xalign=0))

        feeds_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_child(feeds_box)
        root.append(scrolled)

        entry = Gtk.Entry()
        entry.set_placeholder_text(_("URL del feed RSS..."))
        entry.set_hexpand(True)
        add_button = Gtk.Button(label=_("Agregar"))
        entry_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        entry_row.append(entry)
        entry_row.append(add_button)
        root.append(entry_row)

        error_label = Gtk.Label(label="")
        error_label.set_wrap(True)
        root.append(error_label)

        def refresh_feed_list():
            self._clear_box(feeds_box)
            for url in self.news_module.list_feeds():
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
                label = Gtk.Label(label=url, xalign=0, wrap=True)
                label.set_hexpand(True)
                remove_btn = Gtk.Button(label="\u2715")
                remove_btn.add_css_class("flat")
                remove_btn.connect("clicked", self._make_feed_remove_handler(url, refresh_feed_list))
                row.append(label)
                row.append(remove_btn)
                feeds_box.append(row)

        def on_add_clicked(_button):
            url = entry.get_text().strip()
            if not url:
                return
            add_button.set_sensitive(False)
            add_button.set_label(_("Validando..."))
            error_label.set_label("")
            threading.Thread(
                target=self._validate_and_add_feed_thread,
                args=(url, entry, add_button, error_label, refresh_feed_list),
                daemon=True,
            ).start()

        add_button.connect("clicked", on_add_clicked)

        refresh_feed_list()
        dialog.present()

    def _make_feed_remove_handler(self, url, refresh_callback):
        def _handler(button):
            self.news_module.remove_feed(url)
            refresh_callback()
        return _handler

    def _validate_and_add_feed_thread(self, url, entry, add_button, error_label, refresh_callback):
        try:
            self.news_module.add_feed(url)
        except FeedValidationError as exc:
            GLib.idle_add(self._on_add_feed_error, str(exc), add_button, error_label)
            return
        GLib.idle_add(self._on_add_feed_success, entry, add_button, refresh_callback)

    def _on_add_feed_success(self, entry, add_button, refresh_callback):
        entry.set_text("")
        add_button.set_sensitive(True)
        add_button.set_label(_("Agregar"))
        refresh_callback()

    def _on_add_feed_error(self, message, add_button, error_label):
        add_button.set_sensitive(True)
        add_button.set_label(_("Agregar"))
        error_label.set_label(message)

    def _render_notes(self, data):
        self._clear_box(self.notes_stack_box)
        for note in data:
            card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            card.add_css_class("rt-note")
            label = Gtk.Label(label=note["text"], wrap=True, xalign=0)
            label.set_hexpand(True)
            remove_btn = Gtk.Button(label="\u2715")
            remove_btn.add_css_class("flat")
            remove_btn.connect("clicked", self._make_note_remove_handler(note["id"]))
            card.append(label)
            card.append(remove_btn)
            self.notes_stack_box.append(card)

    def _make_note_remove_handler(self, note_id):
        def _handler(button):
            self.notes_module.remove_note(note_id)
        return _handler

    def _on_add_note_clicked(self, widget):
        text = self.notes_entry.get_text().strip()
        if not text:
            return
        self.notes_module.add_note(text)
        self.notes_entry.set_text("")

    def _render_launchers(self, data):
        self._clear_box(self.launchers_box)
        for entry in data:
            overlay = Gtk.Overlay()

            icon_button = Gtk.Button()
            icon_button.add_css_class("flat")
            icon_button.set_tooltip_text(entry["label"])
            icon_image = Gtk.Image.new_from_icon_name(entry.get("icon") or "application-x-executable")
            icon_image.set_pixel_size(40)
            icon_button.set_child(icon_image)
            icon_button.connect(
                "clicked", self._make_launcher_click_handler(entry["id"], entry["exec"])
            )
            overlay.set_child(icon_button)

            remove_button = Gtk.Button()
            remove_label = Gtk.Label()
            remove_label.set_markup('<span color="#ff6a3d"><b>\u2212</b></span>')
            remove_button.set_child(remove_label)
            remove_button.add_css_class("circular")
            remove_button.set_halign(Gtk.Align.END)
            remove_button.set_valign(Gtk.Align.START)
            remove_button.set_visible(False)
            remove_button.connect("clicked", self._make_launcher_remove_handler(entry["id"]))
            overlay.add_overlay(remove_button)

            # Mostrar/ocultar el boton de sacar solo mientras el mouse
            # esta encima del icono -- asi el grid queda limpio en reposo.
            motion = Gtk.EventControllerMotion()
            motion.connect("enter", lambda ctl, x, y, btn=remove_button: btn.set_visible(True))
            motion.connect("leave", lambda ctl, btn=remove_button: btn.set_visible(False))
            overlay.add_controller(motion)

            self.launchers_box.insert(overlay, -1)

    def _make_launcher_click_handler(self, desktop_id, exec_cmd):
        def _handler(button):
            if launch_app(exec_cmd):
                self.launchers_module.register_use(desktop_id)
        return _handler

    def _make_launcher_remove_handler(self, desktop_id):
        def _handler(button):
            self.launchers_module.remove_launcher(desktop_id)
        return _handler

    def _on_add_launcher_clicked(self, button):
        dialog = Gtk.Window(transient_for=self, modal=True)
        dialog.set_title(_("Agregar lanzador"))
        dialog.set_default_size(400, 500)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        root.set_margin_top(12)
        root.set_margin_bottom(12)
        root.set_margin_start(12)
        root.set_margin_end(12)
        dialog.set_child(root)

        search_entry = Gtk.SearchEntry()
        search_entry.set_placeholder_text(_("Buscar aplicación..."))
        root.append(search_entry)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        scrolled.set_child(list_box)
        root.append(scrolled)

        apps = list_installed_apps()

        def populate(filter_text=""):
            self._clear_box(list_box)
            filter_lower = filter_text.lower()
            for app in apps:
                if filter_lower and filter_lower not in app["name"].lower():
                    continue
                row_content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                if app.get("icon"):
                    row_content.append(Gtk.Image.new_from_icon_name(app["icon"]))
                row_content.append(Gtk.Label(label=app["name"], xalign=0))
                row_button = Gtk.Button()
                row_button.set_child(row_content)
                row_button.connect("clicked", self._make_add_launcher_handler(app, dialog))
                list_box.append(row_button)

        populate()
        search_entry.connect("search-changed", lambda entry: populate(entry.get_text()))

        dialog.present()

    def _make_add_launcher_handler(self, app, dialog):
        def _handler(button):
            self.launchers_module.add_launcher(app["id"], app["name"], app["exec"], app["icon"])
            dialog.close()
        return _handler

    def confirm_google_disconnect(self):
        dialog = Gtk.AlertDialog(
            message=_("¿Desconectar tu cuenta de Google?"),
            detail=_("Se revocará el permiso y se quitarán tu agenda, tareas y correo del panel."),
        )
        dialog.set_buttons([_("Cancelar"), _("Desconectar")])
        dialog.set_cancel_button(0)
        dialog.set_default_button(0)
        dialog.choose(self, None, self._on_disconnect_answer)

    def _on_disconnect_answer(self, dialog, result):
        try:
            answer = dialog.choose_finish(result)
        except GLib.Error:
            return
        if answer == 1:
            threading.Thread(target=self._disconnect_google_thread, daemon=True).start()

    def _disconnect_google_thread(self):
        try:
            revoked = GoogleAuthProvider().disconnect()
        except Exception as exc:
            print("[rising-today] google: no se pudo desconectar: {0}".format(exc))
            return
        GLib.idle_add(self._on_google_disconnected, revoked)

    def _on_google_disconnected(self, revoked):
        for button in (self.google_connect_button, self.mail_connect_button):
            button.set_label(_("Conectar Google"))
            button.set_sensitive(True)
        self.mail_status_label.set_label("")
        for module in (self.calendar_module, self.tasks_module, self.mail_module):
            module.refresh_now()
        if not revoked:
            Gtk.AlertDialog(
                message=_("La sesión se borró de este equipo, pero no se pudo revocar el permiso en Google. Podés quitarlo desde tu cuenta de Google."),
            ).show(self)
        return GLib.SOURCE_REMOVE

    def _on_connect_google_clicked(self, button):
        # Un solo flujo OAuth a la vez: con dos, el que vence puede
        # mostrar un Timeout cuando el otro ya conectó.
        for b in (self.google_connect_button, self.mail_connect_button):
            b.set_sensitive(False)
        button.set_label(_("Abriendo navegador..."))
        self.mail_status_label.set_label("")
        threading.Thread(target=self._connect_google_thread, args=(button,), daemon=True).start()

    def _connect_google_thread(self, button):
        try:
            self.calendar_module.connect_google()
        except Exception as exc:
            GLib.idle_add(self._on_connect_google_error, str(exc), button)
            return
        self.tasks_module.refresh_now()
        self.mail_module.refresh_now()
        GLib.idle_add(self._on_connect_google_success, button)

    def _on_connect_google_success(self, button):
        for b in (self.google_connect_button, self.mail_connect_button):
            b.set_label(_("Conectado \u2713"))
            b.set_sensitive(True)

    def _on_connect_google_error(self, message, button):
        for b in (self.google_connect_button, self.mail_connect_button):
            b.set_sensitive(True)
            b.set_label(_("Conectar Google"))
        if button is self.mail_connect_button:
            self.mail_status_label.set_label(_("No se pudo conectar: {0}").format(message))
        else:
            self.calendar_label.set_label(_("No se pudo conectar: {0}").format(message))

    def shutdown(self):
        """Cierre definitivo: detiene todos los modulos."""
        self.manager.stop_all()
        self.launchers_module.stop()
        self.notes_module.stop()

    def hide_to_tray(self):
        """Oculta el panel y pausa los modulos (sin red ni timers mientras no se ve)."""
        self.set_visible(False)
        self.manager.pause_all()

    def show_from_tray(self):
        """Reanuda los modulos (refrescan lo que quedo viejo) y muestra el panel."""
        self.manager.resume_all()
        self.present()

    def _can_hide_to_tray(self):
        can_hide = getattr(self.get_application(), "can_hide", None)
        return bool(can_hide and can_hide())

    def _on_close_request(self, *args):
        if self._can_hide_to_tray():
            # Residente en la bandeja: cerrar la ventana solo la oculta.
            self.hide_to_tray()
            return True
        # Sin bandeja disponible: se cierra la aplicacion como siempre.
        self.shutdown()
        sys.exit(0)
        return False

    def _on_key_pressed(self, controller, keyval, keycode, state):
        if keyval == Gdk.KEY_Escape and self._can_hide_to_tray():
            self.hide_to_tray()
            return True
        return False
