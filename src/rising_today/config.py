"""
Configuracion de credenciales OAuth por proveedor.

IMPORTANTE: este archivo NUNCA contiene client_id/client_secret reales.
Los valores reales viven en ~/.config/rising-today/oauth_config.json,
fuera del repositorio, para no comprometerlos en un repo publico de
GitHub. Ver rising-today/README (seccion "Configuracion OAuth") para el
formato esperado.
"""

import json
import os

CONFIG_PATH = os.path.expanduser(
    "~/Mis_Desarrollos/Rising_Arrow/rising_today_oauth/oauth_config.json"
)

# Formato esperado del archivo:
# {
#   "google": {"client_id": "...", "client_secret": "..."},
#   "microsoft": {"client_id": "...", "client_secret": "..."}
# }


def load_oauth_config():
    """
    Devuelve el dict completo de configuracion OAuth, o {} si el archivo
    no existe todavia (proveedor sin configurar).
    """
    if not os.path.exists(CONFIG_PATH):
        return {}
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except (ValueError, OSError):
        return {}


def get_provider_config(provider):
    """
    Devuelve {"client_id": ..., "client_secret": ...} para un proveedor,
    o None si no esta configurado.
    """
    config = load_oauth_config()
    entry = config.get(provider)
    if not entry or "client_id" not in entry:
        return None
    return entry
