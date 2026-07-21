"""
Deteccion y lanzamiento del cliente de correo default del sistema (ej.
Thunderbird, Evolution, Geary). No hay forma portable entre clientes de
abrir un correo puntual ya recibido por su ID -- cada cliente lo guarda
en su propio storage interno sin un protocolo de deep-link estandar.
Por eso esto solo lanza el cliente en su estado normal de arranque
(tipicamente la bandeja de entrada), no un correo especifico.
"""

import os
import shutil
import subprocess


def _resolve_desktop_file_path(desktop_file):
    """
    Busca el archivo .desktop en los directorios estandar XDG. Necesario
    porque 'gio launch <id>' depende de que XDG_DATA_DIRS incluya el
    directorio correspondiente para resolver el ID a una ruta real -- en
    entornos minimalistas (ej. Sway sin sesion completa de GNOME/XFCE)
    esa variable puede no incluir /usr/share, y gio falla con "no existe
    el fichero" aunque el .desktop si exista en disco.
    """
    search_dirs = [os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")]
    xdg_data_dirs = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share")
    search_dirs.extend(xdg_data_dirs.split(":"))

    for base in search_dirs:
        candidate = os.path.join(base, "applications", desktop_file)
        if os.path.isfile(candidate):
            return candidate
    return None


def get_default_mail_client_desktop_file():
    """
    Devuelve el nombre del .desktop configurado como manejador de
    mailto: (ej. "thunderbird.desktop"), o None si no hay ninguno o
    xdg-mime no esta disponible.
    """
    if not shutil.which("xdg-mime"):
        return None
    try:
        result = subprocess.run(
            ["xdg-mime", "query", "default", "x-scheme-handler/mailto"],
            capture_output=True, text=True, timeout=5,
        )
    except (subprocess.SubprocessError, OSError):
        return None
    desktop_file = result.stdout.strip()
    return desktop_file or None


def launch_mail_client():
    """
    Lanza el cliente de correo default del sistema. Devuelve True si se
    pudo lanzar, False si no hay ninguno configurado o fallo el intento.
    """
    desktop_file = get_default_mail_client_desktop_file()
    if not desktop_file or not shutil.which("gio"):
        return False

    # Preferir la ruta absoluta resuelta a mano; si no se encuentra en
    # ningun directorio XDG conocido, probar igual con el ID crudo por
    # si en este sistema gio lo resuelve solo (no perder ese caso).
    target = _resolve_desktop_file_path(desktop_file) or desktop_file

    try:
        subprocess.Popen(["gio", "launch", target])
        return True
    except OSError:
        return False
