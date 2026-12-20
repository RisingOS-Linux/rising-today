from gi.repository import GLib


class ModuleManager:
    """
    Arranca todos los módulos y reenvía sus actualizaciones (que llegan
    desde threads de background) al hilo principal de GTK vía
    GLib.idle_add — nunca se toca un widget desde otro thread.
    """

    def __init__(self):
        self._modules = []

    def register(self, module_cls, render_callback, **kwargs):
        """
        module_cls: subclase de BaseModule.
        render_callback(data): corre en el main thread de GTK cuando hay
        datos nuevos, y actualiza los widgets correspondientes.
        """
        module = module_cls(on_update=self._make_on_update(render_callback), **kwargs)
        self._modules.append(module)
        return module

    def _make_on_update(self, render_callback):
        def _on_update(module, data):
            GLib.idle_add(render_callback, data)
        return _on_update

    def start_all(self):
        for module in self._modules:
            module.start()

    def stop_all(self):
        for module in self._modules:
            module.stop()

    def pause_all(self):
        """Panel oculto: los modulos dejan de hacer fetch hasta resume_all()."""
        for module in self._modules:
            module.pause()

    def resume_all(self):
        """Panel visible de nuevo: los modulos retoman y refrescan lo viejo."""
        for module in self._modules:
            module.resume()
