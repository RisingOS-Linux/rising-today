class BaseAuthProvider:
    """
    Interfaz común de autenticacion para conectores externos (Google,
    Microsoft, CalDAV/IMAP). Los tokens se guardan via libsecret, nunca en
    texto plano. Implementacion concreta de cada proveedor: proxima
    sesion (OAuth2 Authorization Code + PKCE con servidor loopback local,
    ver RFC 8252 para apps de escritorio publicas).
    """

    def is_authenticated(self):
        raise NotImplementedError

    def get_token(self):
        raise NotImplementedError

    def refresh(self):
        raise NotImplementedError
