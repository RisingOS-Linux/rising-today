# Rising Today

Tablero personal de escritorio para Linux, hecho con GTK4 y Python. Reúne en una sola ventana lo que necesitás mirar al empezar el día: la hora, el clima, tus citas, tus tareas, tus últimos correos, noticias, notas y tus aplicaciones favoritas.

Forma parte del ecosistema de [RisingOS](https://rising-arrow.com/risingos), una distribución basada en Debian 13 (Trixie), pero se puede usar en cualquier sistema con las dependencias instaladas.

## Módulos

| Módulo | Qué hace | Necesita Google |
|---|---|---|
| Reloj | Hora y fecha actual. No usa red. | No |
| Clima | Temperatura y estado del tiempo, con datos de [Open-Meteo](https://open-meteo.com). | No |
| Noticias | Titulares de feeds RSS. Podés administrar tus propias fuentes. | No |
| Notas | Notas personales apiladas, guardadas localmente. | No |
| Lanzadores | Tus apps favoritas, en orden alfabético. | No |
| Agenda | Tus citas de hoy (calendario primario de Google Calendar). Solo lectura. | Sí |
| Tareas | Tus tareas pendientes de hoy (lista por defecto de Google Tasks). Solo lectura. | Sí |
| Correo | Últimos correos recibidos de Gmail: asunto, remitente y hora. | Sí |

## Privacidad

- **Solo lectura.** Rising Today nunca crea ni edita eventos, tareas ni correos.
- **Correo sin contenido.** Usa el permiso `gmail.metadata`: ve asunto, remitente y hora, nunca el cuerpo del mensaje. Al hacer clic en un correo, se abre el hilo en Gmail web.
- **Tokens protegidos.** La sesión con Google se guarda con libsecret (el llavero de tu sistema), no en archivos de texto.
- **Datos locales.** Las notas, los feeds y los lanzadores se guardan en `~/.local/share/rising-today/`.

## Conectar tu cuenta de Google

Si tu paquete incluye la credencial de Rising Arrow, solo tenés que abrir Rising Today y tocar **Conectar Google**. Se abre el navegador para que autorices el acceso (OAuth2 con PKCE y servidor de retorno local).

El repositorio no incluye ninguna credencial. Si corrés desde el código fuente, construís tu propio paquete o preferís usar la tuya:

1. En la [consola de Google Cloud](https://console.cloud.google.com/), creá un proyecto y habilitá las APIs de Calendar, Gmail y Tasks.
2. Creá una credencial **ID de cliente de OAuth** de tipo *Aplicación de escritorio*.
3. Guardá el `client_id` y el `client_secret` en `~/.config/rising-today/oauth_config.json`, con este formato:

```json
{
  "google": {"client_id": "...", "client_secret": "..."}
}
```

Tu archivo tiene prioridad sobre el del paquete (`/usr/share/rising-today/oauth_config.json`). Si no existe ninguno de los dos, los módulos de Google quedan sin configurar y el resto funciona normalmente.

> **Importante:** nunca subas `oauth_config.json` a un repositorio. El `.gitignore` de este proyecto ya lo excluye.

## Instalación

Dependencias: Python 3, GTK4 con PyGObject, libsecret y `python3-secretstorage`.

Para generar el paquete `.deb` e instalarlo:

```bash
make deb
sudo apt install ../rising-today_*_all.deb
```

Para incluir una credencial OAuth dentro del paquete, indicá el archivo al construir:

```bash
RISING_TODAY_OAUTH="$HOME/.config/rising-today/oauth_config.json" make deb
```

Para probarlo desde el código fuente, sin instalar:

```bash
python3 src/rising-today
```

## Estructura del proyecto

```
src/rising-today            # ejecutable
src/rising_today/modules/   # un archivo por módulo
src/rising_today/api/       # clientes de las APIs de Google
src/rising_today/auth/      # OAuth2 + PKCE y almacenamiento de tokens
src/rising_today/ui/        # interfaz GTK4
po/, locale/                # traducciones (gettext)
debian/                     # empaquetado
```

## Licencia

GPL-3.0-or-later. Ver el archivo [LICENSE](LICENSE).

Desarrollado por Francisco Galaso, [Rising Arrow](https://rising-arrow.com).
