"""
Guardado de tokens OAuth via libsecret (keyring de GNOME/XFCE), usando
python3-secretstorage. Nunca se escriben tokens en texto plano a disco.

Cada set de tokens se guarda como un item de secret service, indexado por
atributos {"application": "rising-today", "provider": <nombre>} y con el
secreto en si mismo como un JSON serializado (access_token, refresh_token,
expires_at, scope).
"""

import json
import threading

import secretstorage

APPLICATION = "rising-today"

# Protege el ciclo "leer vencimiento -> refrescar -> guardar" de los tokens:
# calendario, tareas y correo comparten la sesion y arrancan a la vez.
TOKENS_LOCK = threading.Lock()


def _get_collection():
    conn = secretstorage.dbus_init()
    collection = secretstorage.get_default_collection(conn)
    if collection.is_locked():
        collection.unlock()
    return collection


def save_tokens(provider, tokens_dict):
    """
    provider: nombre corto ("google", "microsoft", ...).
    tokens_dict: dict serializable a JSON (access_token, refresh_token,
    expires_at epoch, scope, etc.).
    """
    collection = _get_collection()
    attributes = {"application": APPLICATION, "provider": provider}

    # replace=True reemplaza de forma atomica el item previo con los mismos
    # atributos (no quedan tokens viejos huerfanos). No se borra antes a mano:
    # borrar y crear en dos pasos dejaba una ventana en la que otro thread
    # veia "sin tokens" (parecia una desconexion) o fallaba al borrar un item
    # que ya habia borrado otro.
    secret = json.dumps(tokens_dict).encode("utf-8")
    collection.create_item(
        "Rising Today — {0}".format(provider),
        attributes,
        secret,
        replace=True,
    )


def _find_items(provider):
    """
    Busca en los llaveros existentes, sin crear ninguno: consultar si hay
    sesion no debe pedir una clave a quien nunca conecto su cuenta.
    """
    conn = secretstorage.dbus_init()
    attributes = {"application": APPLICATION, "provider": provider}
    return list(secretstorage.search_items(conn, attributes))


def load_tokens(provider):
    """Devuelve el dict de tokens guardado, o None si no hay nada."""
    items = _find_items(provider)
    if not items:
        return None

    item = max(items, key=lambda i: i.get_modified())
    if item.is_locked():
        item.unlock()
    raw = item.get_secret()
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None


def delete_tokens(provider):
    """Borra los tokens guardados de un proveedor (ej. al 'desconectar')."""
    for item in _find_items(provider):
        if item.is_locked():
            item.unlock()
        item.delete()
