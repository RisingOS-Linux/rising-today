"""
PKCE (Proof Key for Code Exchange, RFC 7636) — protege el flujo de
Authorization Code para clientes publicos (apps de escritorio) que no
pueden guardar un client_secret de forma verdaderamente confidencial.
"""

import base64
import hashlib
import secrets


def _b64url_no_pad(raw_bytes):
    """Base64URL sin padding, tal como exige el RFC 7636."""
    return base64.urlsafe_b64encode(raw_bytes).rstrip(b"=").decode("ascii")


def generate_code_verifier():
    """
    Genera un code_verifier aleatorio de 43-128 caracteres (RFC 7636 4.1).
    32 bytes crudos -> 43 caracteres en base64url, dentro del rango valido.
    """
    return _b64url_no_pad(secrets.token_bytes(32))


def generate_code_challenge(code_verifier):
    """
    code_challenge = BASE64URL-ENCODE(SHA256(code_verifier)) — metodo S256,
    el unico recomendado (RFC 7636 4.2); "plain" no aporta seguridad real.
    """
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return _b64url_no_pad(digest)


def generate_state():
    """Valor anti-CSRF para el parametro state del authorization request."""
    return _b64url_no_pad(secrets.token_bytes(16))
