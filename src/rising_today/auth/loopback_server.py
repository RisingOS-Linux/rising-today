"""
Servidor HTTP loopback (127.0.0.1) para capturar el authorization code
que el navegador devuelve por redireccion, siguiendo el patron estandar
de RFC 8252 (OAuth2 para apps nativas). Vive solo durante el flujo de
login; se cierra apenas recibe el callback (o al superar el timeout).
"""

import http.server
import threading
from urllib.parse import urlparse, parse_qs

from rising_today.i18n import _

SUCCESS_HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Rising Today</title></head>
<body style="font-family: sans-serif; background:#0c1221; color:#e8eaf0;
text-align:center; padding-top:4em;">
<h2 style="color:#ff6a3d;">{title}</h2>
<p>{body}</p>
</body></html>"""


class _CallbackHandler(http.server.BaseHTTPRequestHandler):
    # silenciar el logging por defecto de BaseHTTPRequestHandler a stderr
    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path != "/callback":
            self.send_response(404)
            self.end_headers()
            return

        params = parse_qs(parsed.query)
        self.server.result = {
            "code": params.get("code", [None])[0],
            "state": params.get("state", [None])[0],
            "error": params.get("error", [None])[0],
        }

        if self.server.result["error"]:
            title = _("Autenticación cancelada")
            body = _("Podés cerrar esta pestaña y volver a Rising Today.")
        else:
            title = _("¡Listo!")
            body = _("Ya podés cerrar esta pestaña y volver a Rising Today.")

        html = SUCCESS_HTML.format(title=title, body=body).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html)))
        self.end_headers()
        self.wfile.write(html)

        # cortar el loop de serve_forever() apenas se atendio el callback
        threading.Thread(target=self.server.shutdown, daemon=True).start()


class LoopbackServer:
    """
    Uso:
        server = LoopbackServer()
        redirect_uri = server.redirect_uri()   # ej. http://127.0.0.1:53219/callback
        # ... abrir navegador con el authorization request usando redirect_uri ...
        result = server.wait_for_callback(timeout=180)
        # result = {"code": "...", "state": "...", "error": None}
    """

    def __init__(self, port=0):
        # port=0 -> el SO asigna un puerto libre, evita colisiones
        self._httpd = http.server.HTTPServer(("127.0.0.1", port), _CallbackHandler)
        self._httpd.result = None
        self._thread = None

    def redirect_uri(self):
        return "http://127.0.0.1:{0}/callback".format(self._httpd.server_address[1])

    def wait_for_callback(self, timeout=180):
        """
        Arranca el servidor y bloquea hasta recibir el callback o superar
        el timeout (segundos). Devuelve el dict de resultado, o None si
        vencio el timeout sin respuesta.

        Nota: serve_forever() no expone un timeout global propio (su
        `poll_interval` es solo la frecuencia de chequeo del loop interno),
        asi que el timeout real se hace corriendolo en un thread aparte y
        haciendo join() con limite de tiempo.
        """
        thread = threading.Thread(
            target=self._httpd.serve_forever,
            kwargs={"poll_interval": 0.5},
            daemon=True,
        )
        thread.start()
        thread.join(timeout)

        if thread.is_alive():
            # timeout: nadie completo el login a tiempo
            self._httpd.shutdown()
            thread.join()
            self._httpd.server_close()
            return None

        self._httpd.server_close()
        return self._httpd.result
