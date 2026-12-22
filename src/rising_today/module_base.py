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

    #: refrescar de inmediato al volver a mostrar el panel (ej. el reloj)
    refresh_on_resume = False

    def __init__(self, on_update):
        """
        on_update: callback(module, data) provisto por ModuleManager para
        que el módulo notifique datos nuevos. ModuleManager se encarga de
        reenviarlo al hilo de GTK.
        """
        self._on_update = on_update
        self._stop_event = threading.Event()
        # Corta la espera del loop (refresco forzado o cierre)
        self._wake = threading.Event()
        self._thread = None
        self._cache = None
        # Segundos hasta el proximo intento tras un fallo temporal; lo fija
        # el modulo en fetch() y _run() lo usa una vez en lugar del ciclo normal.
        self.retry_in = None
        # Pausa (panel oculto en la bandeja): con el evento apagado el thread
        # duerme sin hacer red ni timers. Ver pause() / resume().
        self._active = threading.Event()
        self._active.set()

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

    def pause(self):
        """Panel oculto: el thread deja de hacer fetch hasta resume()."""
        self._active.clear()

    def resume(self):
        """
        Panel visible de nuevo. Si el intervalo vencio mientras estaba
        pausado, el loop refresca solo al destrabarse; los modulos con
        refresh_on_resume (el reloj) ademas refrescan siempre.
        """
        if self._active.is_set():
            return
        self._active.set()
        if self.refresh_on_resume:
            self.refresh_now()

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
        self._active.set()  # destraba un thread pausado para que pueda terminar
        self._wake.set()

    def refresh_now(self):
        """
        Fuerza un fetch sin esperar al proximo ciclo (ej. tras un login
        exitoso a Google). Despierta al thread del modulo, asi un fallo
        agenda su reintento; con el panel oculto queda para resume().
        Los modulos sin ciclo usan un thread aparte.
        """
        if self.refresh_interval is not None and self._thread and self._thread.is_alive():
            self._wake.set()
            return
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
            # Pausado: el thread duerme aca hasta que resume() o stop() lo
            # destraben, sin consumir nada.
            self._active.wait()
            self._wake.clear()
            if self._stop_event.is_set():
                break
            self._fetch_once()
            if self.refresh_interval is None:
                break
            # Tras un fallo temporal el modulo pide reintentar pronto
            # (self.retry_in) en vez de esperar el ciclo completo.
            wait = self.retry_in or self.refresh_interval
            self.retry_in = None
            self._wake.wait(wait)


class TemporaryFailureMixin:
    """
    Para modulos cuyo dato es una lista con estado (configured / message):
    un fallo temporal (sin red, timeout, 429/5xx) NO es una desconexion. El
    modulo conserva el ultimo dato valido marcandolo "stale" (o muestra un
    mensaje si todavia no habia nada) y pide reintentar pronto en vez de
    esperar el ciclo completo.

    Uso: class MiModulo(TemporaryFailureMixin, BaseModule), con data_key (la
    clave de la lista en el dato: "messages", "events", "tasks") y
    failure_text() (mensaje traducido para cuando no habia datos). En
    fetch(), al capturar el error: return self.temporary_failure(exc)
    """

    data_key = "items"
    retry_seconds = 60

    def failure_text(self):
        return ""

    def temporary_failure(self, exc):
        """Loguea en una linea (sin traceback) y devuelve el dato del fallo."""
        print("[rising-today] {0}: fallo temporal: {1}".format(self.name, exc))
        return self._failure_data()

    def _failure_data(self):
        self.retry_in = self.retry_seconds
        last = self.get_cache()
        if last and last.get("configured", True) and not last.get("failed"):
            data = dict(last)
            data["stale"] = True
            return data
        return {
            "configured": True,
            "failed": True,
            self.data_key: [],
            "message": self.failure_text(),
        }

    def on_fetch_error(self, exc):
        """Error imprevisto (ya logueado, ej. el keyring): tambien es temporal."""
        data = self._failure_data()
        self._cache = data
        self._on_update(self, data)
