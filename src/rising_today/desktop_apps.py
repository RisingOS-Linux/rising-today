"""
Enumeracion de aplicaciones instaladas via archivos .desktop, siguiendo
la especificacion freedesktop.org Desktop Entry. Se usa tanto para el
set curado del primer arranque como para el dialogo de "agregar
lanzador".
"""

import configparser
import os
import re
import shlex
import subprocess

APPLICATIONS_DIRS = [
    os.path.expanduser("~/.local/share/applications"),
    "/usr/local/share/applications",
    "/usr/share/applications",
]

# Categorias freedesktop usadas para armar el set curado del primer
# arranque (navegador, terminal, gestor de archivos, editor de texto).
DEFAULT_CATEGORY_TARGETS = ["WebBrowser", "TerminalEmulator", "FileManager", "TextEditor"]

_EXEC_FIELD_CODE_RE = re.compile(r"%[fFuUdDnNickvm]")


def _clean_exec(exec_line):
    """Saca los field codes (%f, %U, etc.) del Exec= -- no aplican al lanzar sin argumentos."""
    return _EXEC_FIELD_CODE_RE.sub("", exec_line or "").strip()


def _parse_desktop_file(path):
    parser = configparser.RawConfigParser(strict=False)
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            parser.read_string(f.read())
    except (OSError, configparser.Error):
        return None

    if "Desktop Entry" not in parser:
        return None
    entry = parser["Desktop Entry"]

    if entry.get("Type", "Application") != "Application":
        return None
    if entry.getboolean("NoDisplay", fallback=False):
        return None
    if entry.getboolean("Hidden", fallback=False):
        return None

    exec_line = _clean_exec(entry.get("Exec", ""))
    if not exec_line:
        return None

    name = entry.get("Name", os.path.basename(path))
    icon = entry.get("Icon", "")
    categories = [c for c in entry.get("Categories", "").split(";") if c]

    return {
        "id": os.path.basename(path),
        "name": name,
        "exec": exec_line,
        "icon": icon,
        "categories": categories,
    }


def list_installed_apps():
    """
    Devuelve la lista de apps instaladas visibles (sin NoDisplay/Hidden),
    deduplicadas por id de .desktop (el directorio de usuario tiene
    prioridad sobre el de sistema, mismo orden de precedencia que usa
    XDG), ordenadas por nombre.
    """
    seen_ids = set()
    apps = []
    for directory in APPLICATIONS_DIRS:
        if not os.path.isdir(directory):
            continue
        for filename in sorted(os.listdir(directory)):
            if not filename.endswith(".desktop") or filename in seen_ids:
                continue
            entry = _parse_desktop_file(os.path.join(directory, filename))
            if entry:
                seen_ids.add(filename)
                apps.append(entry)

    apps.sort(key=lambda a: a["name"].lower())
    return apps


def default_curated_launchers():
    """
    Un lanzador por categoria objetivo (navegador, terminal, gestor de
    archivos, editor de texto), tomando la primera app instalada que
    matchee cada categoria. Si no hay ninguna app para una categoria, se
    omite -- no se inventan lanzadores de apps que no existen.
    """
    apps = list_installed_apps()
    curated = []
    used_ids = set()

    for category in DEFAULT_CATEGORY_TARGETS:
        for app in apps:
            if category in app["categories"] and app["id"] not in used_ids:
                curated.append(app)
                used_ids.add(app["id"])
                break

    return curated


def launch_app(exec_line):
    """
    Lanza una app dado su Exec ya limpio de field codes. start_new_session
    para desacoplarla del proceso de Rising Today -- tiene que sobrevivir
    aunque Rising Today se cierre.
    """
    try:
        subprocess.Popen(shlex.split(exec_line), start_new_session=True)
        return True
    except (OSError, ValueError):
        return False
