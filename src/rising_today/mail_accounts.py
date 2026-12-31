"""
Cuentas de correo IMAP. Servidor, puerto y usuario van a un archivo local;
la contraseña, solo al llavero del sistema.

El archivo guarda una lista para admitir varias cuentas; por ahora se usa una.
"""

import json
import os

from rising_today.auth import token_store


def _accounts_path():
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "rising-today", "mail_accounts.json")


def _provider(account):
    return "imap:{0}@{1}".format(account["user"], account["host"])


def _read():
    try:
        with open(_accounts_path(), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    return [
        a for a in data
        if isinstance(a, dict) and {"host", "port", "user"} <= set(a)
    ]


def _write(accounts):
    path = _accounts_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp = path + ".tmp"
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(accounts, handle, indent=2)
    os.replace(temp, path)


def get_account():
    """Datos de la cuenta sin contraseña, o None. No toca el llavero."""
    accounts = _read()
    return accounts[0] if accounts else None


def get_password(account):
    """Contraseña guardada en el llavero, o None."""
    stored = token_store.load_tokens(_provider(account))
    return stored.get("password") if stored else None


def save_account(host, port, user, password, webmail=""):
    account = {"host": host.strip(), "port": int(port), "user": user.strip()}
    webmail = webmail.strip()
    if webmail:
        if not webmail.lower().startswith(("http://", "https://")):
            webmail = "https://" + webmail
        account["webmail"] = webmail
    previous = _read()
    # Primero el llavero: si falla, no queda una cuenta sin contraseña
    token_store.save_tokens(_provider(account), {"password": password})
    _write([account])
    for old in previous:
        if _provider(old) != _provider(account):
            token_store.delete_tokens(_provider(old))


def remove_account():
    for account in _read():
        token_store.delete_tokens(_provider(account))
    _write([])
