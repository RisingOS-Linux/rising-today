# Rising Today

Tablero personal de escritorio para Linux, hecho con GTK4 y Python. Reúne en una sola ventana lo que necesitás mirar al empezar el día: la hora, el clima, tus citas, tus tareas, tus últimos correos, noticias, notas y tus aplicaciones favoritas.

Vive en la bandeja del sistema: se muestra y se oculta con un clic, y mientras está oculto no usa la red.

Forma parte del ecosistema de [RisingOS](https://rising-arrow.com/risingos), una distribución basada en Debian 13 (Trixie), pero se puede usar en cualquier sistema con las dependencias instaladas.

## Módulos

| Módulo | Qué hace | Necesita Google |
|---|---|---|
| Reloj | Hora y fecha actual. No usa red. | No |
| Clima | Temperatura, condición, viento, humedad, amanecer, atardecer y un consejo del día, con datos de [Open-Meteo](https://open-meteo.com). | No |
| Noticias | Ocho notas con su bajada, repartidas entre tus feeds RSS. | No |
| Notas | Notas personales apiladas, guardadas localmente. | No |
| Lanzadores | Tus apps favoritas, en orden alfabético. | No |
| Agenda | Tus citas de hoy del calendario principal, con horario, ubicación y color. Solo lectura. | Sí |
| Tareas | Tus tareas pendientes de hoy (lista por defecto de Google Tasks). Solo lectura. | Sí |
| Correo | Bandeja unificada con los últimos correos de Gmail (sin Promociones, Social ni Foros) y de una cuenta IMAP, con la fuente de cada uno y los nuevos de hoy. | Solo para Gmail |

Si no hay red, cada módulo avisa, conserva los últimos datos y reintenta solo.

## Privacidad

- **Solo lectura.** Rising Today nunca crea ni edita eventos, tareas ni correos.
- **Correo sin contenido.** Usa el permiso `gmail.metadata`: ve asunto, remitente, fecha y etiquetas, nunca el cuerpo del mensaje. Con IMAP se piden solo remitente, asunto, fecha y estado, y nada se marca como leído.
- **Tokens protegidos.** La sesión con Google y la contraseña IMAP se guardan en el llavero de tu sistema (Secret Service), no en archivos de texto.
- **Datos locales.** Las notas, los feeds, los lanzadores y los datos de la cuenta IMAP (sin la contraseña) se guardan en `~/.local/share/rising-today/`. Desinstalar la aplicación no borra esa carpeta.
- **Ubicación.** En el primer arranque se estima por tu dirección IP (ipapi.co). Podés cambiarla desde la tarjeta del clima.

La política completa está en [rising-arrow.com](https://rising-arrow.com/risingos/rising-today/privacidad/).

## Uso

```bash
rising-today            # muestra el panel, o lo alterna si ya está abierto
rising-today --hidden   # arranca solo en la bandeja
rising-today --quit     # cierra la aplicación
```

En el sistema instalado arranca solo, oculto en la bandeja; en la sesión live no se inicia. En RisingOS, **Super+T** muestra u oculta el panel.

Desde el menú del ícono de la bandeja podés mostrar u ocultar el panel y, con una cuenta conectada, desconectarla.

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

### Desconectar

Elegí **Desconectar Google** en el menú de la bandeja. Después de que confirmes, la aplicación revoca el permiso, borra la sesión guardada y limpia las tarjetas.

## Agregar una cuenta IMAP

En la tarjeta de Correo, tocá **Cuenta IMAP** y completá servidor, puerto (SSL, normalmente 993), usuario y contraseña. La conexión se prueba antes de guardar, siempre cifrada y verificando el certificado. El campo **Webmail** es opcional. Por ahora se admite una cuenta IMAP.

Al hacer clic en un correo se abre tu cliente de correo predeterminado. Si no hay ninguno, se abre el hilo en Gmail web o, para la cuenta IMAP, el webmail que hayas indicado.

## Instalación

Dependencias: Python 3, GTK4 con PyGObject, `python3-secretstorage` y un servicio de llavero activo (por ejemplo, GNOME Keyring).

Para construir el paquete `.deb` se necesitan además `debhelper` y `gettext`:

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
make mo                  # compila las traducciones
python3 src/rising-today
```

Si ya hay una copia abierta, ese comando solo la muestra u oculta: cerrala antes con `rising-today --quit`.

## Traducciones

El idioma original de los textos es el español. El catálogo en inglés está en `po/en.po`.

```bash
make po   # actualiza po/en.po con los textos del código
make mo   # compila el catálogo
```

## Estructura del proyecto

```
src/rising-today            # ejecutable
src/rising_today/modules/   # un archivo por módulo
src/rising_today/api/       # clientes de las APIs de Google e IMAP
src/rising_today/auth/      # OAuth2 + PKCE y almacenamiento de tokens
src/rising_today/ui/        # interfaz GTK4
assets/                     # estilos, íconos, autoarranque y regla de Sway
po/                         # traducciones (gettext)
debian/                     # empaquetado
```

## Licencia

GPL-3.0-or-later. Ver el archivo [LICENSE](LICENSE).

Desarrollado por Francisco Galaso, [Rising Arrow](https://rising-arrow.com).
