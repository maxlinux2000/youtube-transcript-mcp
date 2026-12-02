# youtube-transcript-mcp

[English](#english) · [Español](#español)

---

## English

An [MCP](https://modelcontextprotocol.io) server that lets a local LLM read the **original-language transcript** of a YouTube video. It uses [yt-dlp](https://github.com/yt-dlp/yt-dlp), strips timestamps and duplicate lines, and serves the text over **Streamable HTTP** (so it works with clients such as [Page Assist](https://github.com/n4ze3m/page-assist)).

### Features

- **Original transcript only.** It never uses auto-translated subtitles, because each translation layer adds errors. Any spoken language works (Spanish, English, Russian…).
- **Clean text.** No headers, timestamps, tags or the repeated lines typical of YouTube auto-captions.
- **Paginated output**, so long videos fit in a small context window.
- **Self-updating.** On every start it upgrades `yt-dlp`, `yt-dlp-ejs` and Deno before doing anything else.
- **Runs as a user service** (systemd, no root needed) on port `10005`.

### How the track is chosen

1. The original language is taken from the video metadata or from the original automatic-caption track.
2. A **manual** subtitle is used only if it is in that original language.
3. Otherwise the **automatic original** track is used.
4. If only translations exist, the tool returns an error instead of a doubtful transcript.

### Requirements

- Linux with systemd (user services)
- `python3` with the `venv` module (Debian/Ubuntu: `sudo apt install python3-venv`)
- Internet access

YouTube extraction needs a JavaScript runtime. The installer puts [Deno](https://deno.com) inside the virtual environment (via the `deno` PyPI package), so nothing is installed system-wide.

### Install

```bash
git clone https://github.com/<user>/<repo>.git
cd <repo>
chmod +x installer.sh
./installer.sh
```

The installer:

- copies the server to `~/IA/MCP/youtube-transcript/` and creates its virtual environment in `~/IA/MCP/youtube-transcript/venv/`
- installs `mcp<2`, `yt-dlp[default]` and `deno`
- creates and starts the user service `youtube-mcp.service`
- enables *linger* so it starts at boot without an open session (if it lacks permission, it prints the `sudo loginctl enable-linger` command to run)
- configures the service to restart every 7 days, which triggers the update at startup (change `RuntimeMaxSec` in `~/.config/systemd/user/youtube-mcp.service` for another interval)

The endpoint is: **`http://127.0.0.1:10005/mcp`**

Use another port with `YT_MCP_PORT=10010 ./installer.sh`.

### Client setup (Page Assist)

In Page Assist, add an MCP server with:

| Field | Value |
|---|---|
| Transport | Streamable HTTP |
| Server URL | `http://127.0.0.1:10005/mcp` |
| Authentication | No auth |

Any other client that supports Streamable HTTP should work with the same URL.

### Tool

`get_youtube_transcript(url, offset=0, max_chars=20000)`

| Parameter | Description |
|---|---|
| `url` | YouTube video URL (`youtube.com`, `youtu.be`, `m.`, `music.`) |
| `offset` | Character to start from (for long transcripts) |
| `max_chars` | Maximum characters returned per call |

The response starts with a header (title, original language, source: manual or automatic, character range). If there is more text, it tells the model which `offset` to use next.

### Managing the service

```bash
systemctl --user status youtube-mcp        # status
systemctl --user restart youtube-mcp       # restart + update yt-dlp now
journalctl --user -u youtube-mcp -f        # logs
./installer.sh --uninstall                 # remove the service, the venv and the installed copy
```

### Running manually

```bash
pip install "mcp[cli]<2" "yt-dlp[default]" deno
python youtube_transcript_server.py
```

| Variable | Default | Description |
|---|---|---|
| `YT_MCP_HOST` | `127.0.0.1` | Address to listen on |
| `YT_MCP_PORT` | `10005` | Port |
| `YT_MCP_AUTOUPDATE` | `1` | Set to `0` to skip the update at startup |

### Security

- The server listens on `127.0.0.1` only and has **no authentication**. Do not expose it to a network; if you need to, put it behind a reverse proxy with a token.
- It accepts requests without an `Origin` header, from localhost and from browser extensions (`chrome-extension://`, `moz-extension://`, …). Requests from any other website get `403`, and requests with an unexpected `Host` header are rejected.

### Troubleshooting

- **Page Assist says "Legacy MCP SSE endpoints are not supported".** This message is misleading: it appears when the server answers with a 4xx error. Check `journalctl --user -u youtube-mcp -f` while saving the server and look at the status code of `POST /mcp`.
- **"No original-language transcript" error.** The video has no subtitles, or only translations of them.
- **HTTP 429 or blocks from YouTube.** Add `"cookiesfrombrowser": ("firefox",)` (or your browser) to `opts` in `_descargar()`.
- **Missing JavaScript runtime warning in the log.** Run `pip install deno` inside the service's virtual environment, or re-run `./installer.sh`.

### Limitations

- Linux with systemd only (macOS would need a `launchd` equivalent).
- Quality of automatic captions depends on YouTube.
- Log messages and tool descriptions are currently in Spanish.

### Disclaimer

This tool downloads content from YouTube through yt-dlp. YouTube's Terms of Service restrict some automated uses. It is intended for personal use, and you are responsible for how you use it.

### License

MIT

---

## Español

Un servidor [MCP](https://modelcontextprotocol.io) que permite a un LLM local leer la **transcripción en el idioma original** de un video de YouTube. Usa [yt-dlp](https://github.com/yt-dlp/yt-dlp), elimina marcas de tiempo y líneas duplicadas, y sirve el texto por **Streamable HTTP** (compatible con clientes como [Page Assist](https://github.com/n4ze3m/page-assist)).

### Características

- **Solo la transcripción original.** Nunca usa subtítulos traducidos automáticamente, porque cada capa de traducción suma errores. Funciona con cualquier idioma hablado (español, inglés, ruso…).
- **Texto limpio.** Sin cabeceras, marcas de tiempo, etiquetas ni las líneas repetidas típicas de los subtítulos automáticos de YouTube.
- **Salida paginada**, para que los videos largos quepan en una ventana de contexto pequeña.
- **Se actualiza solo.** En cada arranque, antes de nada, actualiza `yt-dlp`, `yt-dlp-ejs` y Deno.
- **Se ejecuta como servicio de usuario** (systemd, sin root) en el puerto `10005`.

### Cómo se elige la pista

1. El idioma original se obtiene de los metadatos del video o de la pista automática original.
2. Un subtítulo **manual** solo se usa si está en ese idioma original.
3. Si no, se usa la pista **automática original**.
4. Si solo existen traducciones, el tool devuelve un error en lugar de una transcripción dudosa.

### Requisitos

- Linux con systemd (servicios de usuario)
- `python3` con el módulo `venv` (Debian/Ubuntu: `sudo apt install python3-venv`)
- Acceso a Internet

La extracción de YouTube necesita un runtime de JavaScript. El instalador mete [Deno](https://deno.com) dentro del entorno virtual (con el paquete `deno` de PyPI), así que no se instala nada en el sistema.

### Instalación

```bash
git clone https://github.com/<usuario>/<repo>.git
cd <repo>
chmod +x installer.sh
./installer.sh
```

El instalador:

- copia el servidor a `~/IA/MCP/youtube-transcript/` y crea su entorno virtual en `~/IA/MCP/youtube-transcript/venv/`
- instala `mcp<2`, `yt-dlp[default]` y `deno`
- crea y arranca el servicio de usuario `youtube-mcp.service`
- activa *linger* para que arranque con el equipo sin sesión abierta (si no tiene permisos, muestra el comando `sudo loginctl enable-linger` que debes ejecutar)
- configura el servicio para relanzarse cada 7 días, lo que dispara la actualización al arrancar (cambia `RuntimeMaxSec` en `~/.config/systemd/user/youtube-mcp.service` para otro intervalo)

El endpoint es: **`http://127.0.0.1:10005/mcp`**

Para usar otro puerto: `YT_MCP_PORT=10010 ./installer.sh`.

### Configuración del cliente (Page Assist)

En Page Assist, añade un servidor MCP con:

| Campo | Valor |
|---|---|
| Transport | Streamable HTTP |
| Server URL | `http://127.0.0.1:10005/mcp` |
| Authentication | No auth |

Cualquier otro cliente compatible con Streamable HTTP debería funcionar con la misma URL.

### Tool

`get_youtube_transcript(url, offset=0, max_chars=20000)`

| Parámetro | Descripción |
|---|---|
| `url` | URL del video de YouTube (`youtube.com`, `youtu.be`, `m.`, `music.`) |
| `offset` | Carácter desde el que empezar (para transcripciones largas) |
| `max_chars` | Máximo de caracteres devueltos en cada llamada |

La respuesta empieza con una cabecera (título, idioma original, fuente: manual o automática, rango de caracteres). Si queda más texto, indica al modelo qué `offset` usar a continuación.

### Gestión del servicio

```bash
systemctl --user status youtube-mcp        # estado
systemctl --user restart youtube-mcp       # reiniciar y actualizar yt-dlp ahora
journalctl --user -u youtube-mcp -f        # logs
./installer.sh --uninstall                 # eliminar el servicio, el venv y la copia instalada
```

### Ejecución manual

```bash
pip install "mcp[cli]<2" "yt-dlp[default]" deno
python youtube_transcript_server.py
```

| Variable | Por defecto | Descripción |
|---|---|---|
| `YT_MCP_HOST` | `127.0.0.1` | Dirección en la que escucha |
| `YT_MCP_PORT` | `10005` | Puerto |
| `YT_MCP_AUTOUPDATE` | `1` | Pon `0` para no actualizar al arrancar |

### Seguridad

- El servidor escucha solo en `127.0.0.1` y **no tiene autenticación**. No lo expongas a la red; si lo necesitas, colócalo detrás de un proxy inverso con token.
- Acepta peticiones sin cabecera `Origin`, de localhost y de extensiones de navegador (`chrome-extension://`, `moz-extension://`, …). Las peticiones de cualquier otra página web reciben `403`, y las que llegan con una cabecera `Host` inesperada se rechazan.

### Solución de problemas

- **Page Assist dice "Legacy MCP SSE endpoints are not supported".** Este mensaje engaña: aparece cuando el servidor responde con un error 4xx. Mira `journalctl --user -u youtube-mcp -f` mientras guardas el servidor y comprueba el código de estado de `POST /mcp`.
- **Error "No hay una transcripción en el idioma original".** El video no tiene subtítulos, o solo tiene traducciones.
- **Error HTTP 429 o bloqueos de YouTube.** Añade `"cookiesfrombrowser": ("firefox",)` (o tu navegador) a `opts` en `_descargar()`.
- **Aviso de runtime JavaScript ausente en el log.** Ejecuta `pip install deno` dentro del entorno virtual del servicio, o vuelve a lanzar `./installer.sh`.

### Limitaciones

- Solo Linux con systemd (en macOS haría falta un equivalente con `launchd`).
- La calidad de los subtítulos automáticos depende de YouTube.
- Los mensajes de log y las descripciones del tool están actualmente en español.

### Aviso legal

Esta herramienta descarga contenido de YouTube mediante yt-dlp. Las condiciones de uso de YouTube restringen algunos usos automatizados. Está pensada para uso personal y eres responsable del uso que hagas de ella.

### Licencia

MIT
 