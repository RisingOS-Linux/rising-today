"""
Configuracion de credenciales OAuth por proveedor.

IMPORTANTE: este archivo NUNCA contiene client_id/client_secret reales.
Los valores reales viven fuera del repositorio: los del paquete en
/usr/share/rising-today/oauth_config.json y, con prioridad, los propios
del usuario en ~/.config/rising-today/oauth_config.json. Ver rising-today/README (seccion "Configuracion OAuth") para el
formato esperado.
"""

import json
import os

SYSTEM_CONFIG_PATH = "/usr/share/rising-today/oauth_config.json"
USER_CONFIG_PATH = os.path.expanduser("~/.config/rising-today/oauth_config.json")

# Formato esperado del archivo:
# {
#   "google": {"client_id": "...", "client_secret": "..."},
#   "microsoft": {"client_id": "...", "client_secret": "..."}
# }


def _read_config(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (ValueError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def load_oauth_config():
    """
    Une la configuracion del paquete con la del usuario, que tiene
    prioridad por proveedor. Devuelve {} si no hay ninguna.
    """
    config = _read_config(SYSTEM_CONFIG_PATH)
    config.update(_read_config(USER_CONFIG_PATH))
    return config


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
