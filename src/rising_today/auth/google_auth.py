"""
GoogleAuthProvider: implementacion concreta de BaseAuthProvider para
Google (Calendar, Tasks, Gmail), usando Authorization Code + PKCE (sin
depender de que el client_secret se mantenga confidencial — es el patron
recomendado por Google para apps de escritorio, RFC 8252).
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

from rising_today.auth import pkce, token_store
from rising_today.auth.loopback_server import LoopbackServer
from rising_today.auth_base import BaseAuthProvider
from rising_today.config import get_provider_config
from rising_today.i18n import _

AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"

# Menor privilegio posible para lo que pide la spec de Rising Today:
# solo lectura de calendario/tareas, y solo metadata de Gmail (nunca
# el cuerpo del correo).
SCOPES = [
    "https://www.googleapis.com/auth/calendar.events.owned.readonly",
    "https://www.googleapis.com/auth/calendar.calendars.readonly",
    "https://www.googleapis.com/auth/calendar.calendarlist.readonly",
    "https://www.googleapis.com/auth/tasks.readonly",
    "https://www.googleapis.com/auth/gmail.metadata",
]

PROVIDER_NAME = "google"

# margen de seguridad antes de considerar un access_token vencido, para
# no arrancar una llamada a la API justo cuando el token expira en el medio
EXPIRY_MARGIN_SECONDS = 60


class GoogleAuthNotConfigured(Exception):
    """No hay client_id/client_secret en ~/.config/rising-today/oauth_config.json."""


class GoogleAuthTemporaryError(Exception):
    """
    Fallo pasajero al hablar con Google (sin red, timeout, 429/5xx). NO
    significa que la sesion se perdio: no hay que pedir reconectar.
    """


class GoogleAuthProvider(BaseAuthProvider):
    def __init__(self):
        self._config = get_provider_config(PROVIDER_NAME)

    def _require_config(self):
        if not self._config:
            raise GoogleAuthNotConfigured(
                _("Falta configurar Google en ~/.config/rising-today/oauth_config.json")
            )
        return self._config

    def is_authenticated(self):
        if not self._config:
            return False
        return token_store.load_tokens(PROVIDER_NAME) is not None

    def authenticate(self, browser_timeout=180):
        """
        Dispara el flujo interactivo completo (abre el navegador, levanta
        el servidor loopback, intercambia el code por tokens). Bloquea
        hasta que el usuario complete el login o venza el timeout.
        Se llama desde un thread de background, nunca desde el main
        thread de GTK.
        """
        config = self._require_config()

        code_verifier = pkce.generate_code_verifier()
        code_challenge = pkce.generate_code_challenge(code_verifier)
        state = pkce.generate_state()

        server = LoopbackServer()
        redirect_uri = server.redirect_uri()

        auth_params = {
            "client_id": config["client_id"],
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(SCOPES),
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "state": state,
            "access_type": "offline",  # necesario para recibir refresh_token
            "prompt": "consent",       # fuerza refresh_token tambien en re-logins
        }
        auth_url = AUTH_ENDPOINT + "?" + urllib.parse.urlencode(auth_params)
        webbrowser.open(auth_url)

        result = server.wait_for_callback(timeout=browser_timeout)

        if result is None:
            raise TimeoutError(_("Timeout esperando la respuesta del navegador."))
        if result.get("error"):
            raise PermissionError(_("Login cancelado o denegado: {0}").format(result["error"]))
        if result.get("state") != state:
            # posible CSRF o respuesta de otra request vieja: nunca continuar
            raise PermissionError(_("El parametro state no coincide, se descarta la respuesta."))

        tokens = self._exchange_code(config, result["code"], redirect_uri, code_verifier)
        token_store.save_tokens(PROVIDER_NAME, tokens)
        return tokens

    def _exchange_code(self, config, code, redirect_uri, code_verifier):
        data = urllib.parse.urlencode({
            "client_id": config["client_id"],
            "client_secret": config["client_secret"],
            "code": code,
            "code_verifier": code_verifier,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
        }).encode("ascii")

        return self._post_token_request(data)

    def _post_token_request(self, data):
        request = urllib.request.Request(
            TOKEN_ENDPOINT, data=data, method="POST",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            if exc.code in (400, 401, 403):
                # Rechazo real (refresh_token revocado o vencido, cliente invalido).
                raise PermissionError(_("Google rechazo el pedido de token: {0}").format(body))
            # 429 / 5xx: problema pasajero de Google, no una sesion perdida.
            raise GoogleAuthTemporaryError(
                _("Google respondio {0} al pedir el token").format(exc.code)
            )
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            raise GoogleAuthTemporaryError(
                _("No se pudo contactar a Google: {0}").format(exc)
            )

        now = time.time()
        return {
            "access_token": payload["access_token"],
            # Google no siempre reenvia refresh_token en cada respuesta
            # (solo la primera vez, o con prompt=consent); si no vino,
            # conservamos el que ya teniamos guardado.
            "refresh_token": payload.get("refresh_token"),
            "expires_at": now + payload.get("expires_in", 3600),
            "scope": payload.get("scope", ""),
        }

    def refresh(self):
        config = self._require_config()
        current = token_store.load_tokens(PROVIDER_NAME)
        if not current or not current.get("refresh_token"):
            raise PermissionError("No hay refresh_token guardado; hace falta re-autenticar.")

        data = urllib.parse.urlencode({
            "client_id": config["client_id"],
            "client_secret": config["client_secret"],
            "refresh_token": current["refresh_token"],
            "grant_type": "refresh_token",
        }).encode("ascii")

        new_tokens = self._post_token_request(data)
        # el refresh_token original sigue valido salvo que Google mande uno nuevo
        if not new_tokens.get("refresh_token"):
            new_tokens["refresh_token"] = current["refresh_token"]

        token_store.save_tokens(PROVIDER_NAME, new_tokens)
        return new_tokens

    def get_token(self):
        """
        Devuelve un access_token valido, refrescando automaticamente si
        esta vencido o por vencer. Lanza PermissionError si no hay sesion.
        """
        tokens = token_store.load_tokens(PROVIDER_NAME)
        if tokens is None:
            raise PermissionError("Google no esta autenticado todavia.")

        if time.time() >= (tokens["expires_at"] - EXPIRY_MARGIN_SECONDS):
            # Un solo thread refresca; los demas esperan y reutilizan el
            # token nuevo en vez de refrescar todos a la vez.
            with token_store.TOKENS_LOCK:
                tokens = token_store.load_tokens(PROVIDER_NAME)
                if tokens is None:
                    raise PermissionError("Google no esta autenticado todavia.")
                if time.time() >= (tokens["expires_at"] - EXPIRY_MARGIN_SECONDS):
                    tokens = self.refresh()

        return tokens["access_token"]

    def disconnect(self):
        """
        Borra la sesion local y revoca el permiso en Google. Devuelve False
        si no se pudo revocar (la sesion local se borra igual).
        """
        import urllib.parse
        import urllib.request

        # Mismo candado que el refresco: asi no vuelve a guardar el token.
        with token_store.TOKENS_LOCK:
            tokens = token_store.load_tokens(PROVIDER_NAME)
            token_store.delete_tokens(PROVIDER_NAME)
        if tokens is None:
            return True
        token = tokens.get("refresh_token") or tokens.get("access_token")
        data = urllib.parse.urlencode({"token": token}).encode("ascii")
        try:
            with urllib.request.urlopen(
                "https://oauth2.googleapis.com/revoke", data=data, timeout=10
            ):
                return True
        except OSError as exc:
            print("[rising-today] google: no se pudo revocar: {0}".format(exc))
            return False
