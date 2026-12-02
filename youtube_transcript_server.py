"""Servidor MCP: transcripción ORIGINAL de un video de YouTube (sin traducciones).

Instalación (mejor con installer.sh):
    pip install "mcp[cli]<2" "yt-dlp[default]" deno

Al arrancar, antes de nada, actualiza yt-dlp (y yt-dlp-ejs y deno) con pip.
YouTube necesita un runtime de JavaScript: se usa deno, node o bun si hay alguno.

Ejecución (Streamable HTTP en http://127.0.0.1:10005/mcp):
    python youtube_transcript_server.py

Variables de entorno opcionales: YT_MCP_HOST (127.0.0.1), YT_MCP_PORT (10005),
YT_MCP_AUTOUPDATE (1; pon 0 para no actualizar al arrancar).
"""
import html
import os
import re
import shutil
import subprocess
import sys
from functools import lru_cache
from importlib import metadata
from urllib.parse import urlparse


def _log(msg: str) -> None:
    print(f"[youtube-mcp] {msg}", file=sys.stderr, flush=True)


def _version(paquete: str) -> str:
    try:
        return metadata.version(paquete)
    except metadata.PackageNotFoundError:
        return "no instalado"


def actualizar_dependencias() -> None:
    """Actualiza yt-dlp (con yt-dlp-ejs) y deno. Nunca impide arrancar el servidor."""
    if os.environ.get("YT_MCP_AUTOUPDATE", "1") == "0":
        _log("Actualización automática desactivada (YT_MCP_AUTOUPDATE=0).")
        return
    antes = _version("yt-dlp")
    try:
        r = subprocess.run(
            [sys.executable, "-m", "pip", "install", "--quiet", "--upgrade",
             "--retries", "1", "--timeout", "10", "yt-dlp[default]", "deno"],
            capture_output=True, text=True, timeout=180)
        if r.returncode != 0:
            _log(f"No se pudo actualizar (sigo con lo instalado): {r.stderr.strip()[-300:]}")
            return
    except Exception as e:  # sin red, pip ausente, timeout...
        _log(f"No se pudo actualizar (sigo con lo instalado): {e}")
        return
    despues = _version("yt-dlp")
    _log(f"yt-dlp {antes} → {despues}" if antes != despues else f"yt-dlp {despues} (sin cambios)")


actualizar_dependencias()  # antes de importar yt_dlp, para usar la versión nueva

import yt_dlp  # noqa: E402
from mcp.server.fastmcp import FastMCP  # noqa: E402
from mcp.server.transport_security import TransportSecuritySettings  # noqa: E402
from starlette.middleware.cors import CORSMiddleware  # noqa: E402
from starlette.middleware.trustedhost import TrustedHostMiddleware  # noqa: E402
from starlette.responses import PlainTextResponse  # noqa: E402

HOST = os.environ.get("YT_MCP_HOST", "127.0.0.1")  # solo local: no hay autenticación
PORT = int(os.environ.get("YT_MCP_PORT", "10005"))

# La validación de Origin de la librería no admite extensiones de navegador
# (chrome-extension://..., moz-extension://...), así que la sustituimos por la
# nuestra (ver crear_app). stateless + JSON: sin sesiones, sobrevive a reinicios.
mcp = FastMCP(
    "youtube-transcript", host=HOST, port=PORT,
    stateless_http=True, json_response=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)

# Orígenes permitidos: páginas locales y extensiones de navegador. Cualquier
# página web externa que intente llamar a este servidor recibe 403.
ORIGEN_PERMITIDO = (
    r"^((chrome|moz|edge|safari-web)-extension://[\w.-]+"
    r"|https?://(127\.0\.0\.1|localhost|\[::1\])(:\d+)?)$"
)

HOSTS_VALIDOS = {"youtube.com", "www.youtube.com", "m.youtube.com",
                 "music.youtube.com", "youtu.be"}


def detectar_runtime_js() -> dict:
    """Busca deno/node/bun (primero junto al Python del venv, luego en el PATH).

    Devuelve la config para yt-dlp, p. ej. {"deno": {"path": "..."}}, o {} si no hay.
    """
    buscar = os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", "")
    for nombre in ("deno", "node", "bun"):
        ruta = shutil.which(nombre, path=buscar)
        if ruta:
            _log(f"Runtime JavaScript: {nombre} ({ruta})")
            return {nombre: {"path": ruta}}
    _log("AVISO: no hay deno, node ni bun; YouTube puede fallar. Instala: pip install deno")
    return {}


RUNTIME_JS = detectar_runtime_js()


def vtt_a_texto(vtt: str) -> str:
    """Quita cabeceras, marcas de tiempo, etiquetas y duplicados consecutivos."""
    lineas = []
    for linea in vtt.splitlines():
        linea = linea.strip()
        if not linea:
            continue
        if linea.startswith(("WEBVTT", "Kind:", "Language:", "NOTE", "STYLE")):
            continue
        if "-->" in linea or linea.isdigit():
            continue
        linea = html.unescape(re.sub(r"<[^>]+>", "", linea)).strip()
        if linea and (not lineas or lineas[-1] != linea):
            lineas.append(linea)
    return "\n".join(lineas)


def _base(codigo: str) -> str:
    return codigo.split("-")[0].lower()


def _vtt(formatos):
    return next((f for f in formatos if f.get("ext") == "vtt"), None)


def elegir_pista(info: dict):
    """Elige la pista en el idioma ORIGINAL del video, nunca una traducida.

    Devuelve (url, idioma, origen) o None si no hay una pista fiable.
    """
    manuales = info.get("subtitles") or {}
    auto = info.get("automatic_captions") or {}

    # Pista automática original: clave "xx-orig" o, si no, la que no lleva tlang=
    auto_orig = None
    for clave, fmts in auto.items():
        f = _vtt(fmts)
        if f and clave.endswith("-orig"):
            auto_orig = (clave.removesuffix("-orig"), f)
            break
    if not auto_orig:
        for clave, fmts in auto.items():
            f = _vtt(fmts)
            if f and "tlang=" not in f["url"]:
                auto_orig = (clave, f)
                break

    # Idioma original: metadato del video o idioma de la pista automática original
    idioma = info.get("language") or (auto_orig[0] if auto_orig else None)

    # 1) Subtítulo manual, solo si está en el idioma original
    if idioma:
        for clave, fmts in manuales.items():
            f = _vtt(fmts)
            if f and _base(clave) == _base(idioma):
                return f["url"], clave, "manual"

    # 2) Subtítulo automático original
    if auto_orig:
        return auto_orig[1]["url"], auto_orig[0], "automática (original)"

    # 3) Único manual disponible y sin ninguna pista para verificar el idioma
    if not idioma and len(manuales) == 1:
        clave, fmts = next(iter(manuales.items()))
        f = _vtt(fmts)
        if f:
            return f["url"], clave, "manual (idioma original no verificado)"
    return None


def _url_valida(url: str) -> bool:
    p = urlparse(url)
    return p.scheme in ("http", "https") and p.hostname in HOSTS_VALIDOS


@lru_cache(maxsize=16)
def _descargar(url: str) -> tuple[str, str, str, str]:
    """Devuelve (titulo, idioma, origen, texto)."""
    opts = {"skip_download": True, "quiet": True,
            "no_warnings": True, "noplaylist": True}
    if RUNTIME_JS:
        opts["js_runtimes"] = RUNTIME_JS
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
        pista = elegir_pista(info)
        if not pista:
            raise ValueError("No hay una transcripción en el idioma original "
                             "(solo existen traducciones o ninguna pista).")
        url_sub, idioma, origen = pista
        vtt = ydl.urlopen(url_sub).read().decode("utf-8")
    texto = vtt_a_texto(vtt)
    if not texto:
        raise ValueError("La pista de subtítulos está vacía.")
    return info.get("title", ""), idioma, origen, texto


@mcp.tool()
def get_youtube_transcript(url: str, offset: int = 0, max_chars: int = 20000) -> str:
    """Obtiene la transcripción ORIGINAL (sin marcas de tiempo ni traducciones)
    de un video de YouTube, en el idioma en que se habla el video.

    Args:
        url: URL del video de YouTube.
        offset: carácter desde el que empezar (para transcripciones largas).
        max_chars: máximo de caracteres a devolver en esta llamada.
    """
    if not _url_valida(url):
        return "Error: la URL no es de YouTube."
    try:
        titulo, idioma, origen, texto = _descargar(url)
    except Exception as e:  # DownloadError, ValueError, red...
        return f"Error al obtener la transcripción: {e}"

    total = len(texto)
    trozo = texto[offset:offset + max_chars]
    fin = offset + len(trozo)
    cabecera = (f"Título: {titulo}\nIdioma original: {idioma}\nFuente: {origen}\n"
                f"Caracteres {offset}-{fin} de {total}")
    if fin < total:
        cabecera += f"\n(Quedan más: vuelve a llamar con offset={fin})"
    return f"{cabecera}\n\n{trozo}"


class RechazarOrigenAjeno:
    """Responde 403 si la petición trae un Origin que no sea local ni de extensión."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            origen = next((v.decode("latin-1") for k, v in scope["headers"]
                           if k == b"origin"), None)
            if origen is not None and not re.match(ORIGEN_PERMITIDO, origen):
                await PlainTextResponse("Origin no permitido", status_code=403)(
                    scope, receive, send)
                return
        await self.app(scope, receive, send)


def crear_app():
    app = mcp.streamable_http_app()  # endpoint: /mcp
    # El último middleware añadido es el más externo: CORS responde al preflight.
    app.add_middleware(RechazarOrigenAjeno)
    app.add_middleware(TrustedHostMiddleware,
                       allowed_hosts=["127.0.0.1", "localhost", HOST])
    app.add_middleware(CORSMiddleware, allow_origin_regex=ORIGEN_PERMITIDO,
                       allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
                       allow_headers=["*"], expose_headers=["mcp-session-id"])
    return app


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(crear_app(), host=HOST, port=PORT, log_level="info")
