"""
Cuentas de correo IMAP. Servidor, puerto y usuario van a un archivo local;
la contraseña, solo al llavero del sistema.
"""

import json
import os

from rising_today.auth import token_store


def _accounts_path():
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "rising-today", "mail_accounts.json")


def _provider(account):
    return "imap:{0}@{1}".format(account["user"], account["host"])


def _same(a, b):
    return _provider(a).lower() == _provider(b).lower()


def get_accounts():
    """Datos de las cuentas sin contraseña. No toca el llavero."""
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


def get_password(account):
    """Contraseña guardada en el llavero, o None."""
    stored = token_store.load_tokens(_provider(account))
    return stored.get("password") if stored else None


def save_account(host, port, user, password, webmail=""):
    """Agrega la cuenta; si ya existe (mismo usuario y servidor), la actualiza."""
    account = {"host": host.strip(), "port": int(port), "user": user.strip()}
    webmail = webmail.strip()
    if webmail:
        if not webmail.lower().startswith(("http://", "https://")):
            webmail = "https://" + webmail
        account["webmail"] = webmail

    accounts = get_accounts()
    previous = None
    for index, old in enumerate(accounts):
        if _same(old, account):
            previous, accounts[index] = old, account
            break
    else:
        accounts.append(account)

    # Primero el llavero: si falla, no queda una cuenta sin contraseña
    token_store.save_tokens(_provider(account), {"password": password})
    _write(accounts)
    if previous and _provider(previous) != _provider(account):
        token_store.delete_tokens(_provider(previous))


def remove_account(account):
    token_store.delete_tokens(_provider(account))
    _write([a for a in get_accounts() if not _same(a, account)])
