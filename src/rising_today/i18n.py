import gettext
import locale
import os

DOMAIN = "rising-today"

_here = os.path.dirname(os.path.realpath(__file__))
if _here == "/usr/lib/rising_today":
    LOCALE_DIR = "/usr/share/locale"
else:
    # Dev: este archivo vive en <repo>/src/rising_today/i18n.py
    LOCALE_DIR = os.path.normpath(os.path.join(_here, "..", "..", "locale"))

try:
    locale.setlocale(locale.LC_ALL, "")
except locale.Error:
    pass

gettext.bindtextdomain(DOMAIN, LOCALE_DIR)
gettext.textdomain(DOMAIN)
_ = gettext.gettext
