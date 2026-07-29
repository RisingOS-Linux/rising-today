"""
Resolucion de la ruta de assets (CSS, etc.), mismo patron que usa
i18n.py para LOCALE_DIR: en dev, relativo al repo; instalado, bajo
/usr/share/rising-today.
"""

import os

_here = os.path.dirname(os.path.realpath(__file__))

if _here == "/usr/lib/rising_today":
    ASSETS_DIR = "/usr/share/rising-today"
else:
    ASSETS_DIR = os.path.normpath(os.path.join(_here, "..", "..", "assets"))
