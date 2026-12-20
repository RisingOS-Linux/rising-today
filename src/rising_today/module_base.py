"""
BaseModule: interfaz común para cada módulo/columna de Rising Today.

Cada módulo corre su propio ciclo de fetch/cache/error en un thread daemon
aparte del proceso principal (GTK vive solo en el main thread). NUNCA tocar
widgets GTK desde fetch() — eso pasa solo en el callback render() que
ModuleManager invoca vía GLib.idle_add.
"""

import threading
import traceback


class BaseModule:
    """Clase base para todos los módulos (clima, calendario, tareas, etc.)."""

    #: nombre corto usado en logs de error, sobreescribir en cada módulo
    name = "base"

    #: segundos entre refrescos automáticos (None = una sola vez / on-demand)
    refresh_interval = None

    def __init__(self, on_update):
        """
        on_update: callback(module, data) provisto por ModuleManager para
        que el módulo notifique datos nuevos. ModuleManager se encarga de
        reenviarlo al hilo de GTK.
        """
        self._on_update = on_update
        self._stop_event = threading.Event()
        self._thread = None
        self._cache = None
        # Segundos hasta el proximo intento tras un fallo temporal; lo fija
        # el modulo en fetch() y _run() lo usa una vez en lugar del ciclo normal.
        self.retry_in = None

    def fetch(self):
        """
        Traer datos nuevos (red, disco). Corre en background thread.
        Debe manejar sus propios timeouts/errores y devolver None en caso
        de fallo — eso deja el último cache válido sin pisar.
        Sobreescribir en cada módulo concreto.
        """
        raise NotImplementedError

    def on_fetch_error(self, exc):
        """
        Hook opcional: se llama (en el thread del modulo) cuando fetch() lanza
        una excepcion imprevista, ya logueada. Por defecto no hace nada y
        queda el ultimo cache; un modulo puede sobreescribirlo para avisar a
        su tarjeta (ej. correo).
        """

    def get_cache(self):
        """Último dato válido conocido (para no perder estado en un fallo)."""
        return self._cache

    def start(self):
        """Arranca el thread del módulo (loop de refresco si aplica)."""
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        """Señala al thread que corte el loop (se llama al cerrar la ventana)."""
        self._stop_event.set()

    def refresh_now(self):
        """
        Fuerza un fetch inmediato en un thread aparte, sin esperar al
        proximo ciclo del loop normal. Util para refrescar un modulo
        justo despues de un evento externo (ej. login exitoso a Google).
        """
        threading.Thread(target=self._fetch_once, daemon=True).start()

    def _fetch_once(self):
        try:
            data = self.fetch()
            if data is not None:
                self._cache = data
                self._on_update(self, self._cache)
        except Exception as exc:
            # Un módulo roto nunca debe tirar abajo el proceso ni a los
            # demás módulos — loguear a stderr y seguir con el cache.
            print("[rising-today] modulo '{0}' fallo:".format(self.name))
            traceback.print_exc()
            try:
                self.on_fetch_error(exc)
            except Exception:
                traceback.print_exc()

    def _run(self):
        while not self._stop_event.is_set():
            self._fetch_once()
            if self.refresh_interval is None:
                break
            # Tras un fallo temporal el modulo pide reintentar pronto
            # (self.retry_in) en vez de esperar el ciclo completo.
            wait = self.retry_in or self.refresh_interval
            self.retry_in = None
            self._stop_event.wait(wait)
