#!/usr/bin/env bash
# Instala el servidor MCP de transcripciones de YouTube como servicio de usuario
# (systemd --user), escuchando en http://127.0.0.1:10005/mcp
#
# Uso:
#   ./installer.sh              instala o reinstala (el servidor se actualiza solo al arrancar)
#   ./installer.sh --uninstall  elimina el servicio y los archivos
#
# Variables opcionales: YT_MCP_PORT (10005), YT_MCP_HOST (127.0.0.1)
set -euo pipefail

NOMBRE="youtube-mcp"
PORT="${YT_MCP_PORT:-10005}"
HOST="${YT_MCP_HOST:-127.0.0.1}"
DIR_INSTALL="$HOME/IA/MCP/youtube-transcript"
# Ubicaciones de versiones anteriores del instalador (se limpian al terminar bien)
DIR_ANTIGUO="$HOME/.local/share/$NOMBRE"
DIR_INTERMEDIO="$HOME/IA/MCP"
DIR_SERVICIO="$HOME/.config/systemd/user"
ARCHIVO_SERVICIO="$DIR_SERVICIO/$NOMBRE.service"
DIR_ORIGEN="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ORIGEN="$DIR_ORIGEN/youtube_transcript_server.py"

if ! command -v systemctl >/dev/null 2>&1; then
  echo "Error: este instalador necesita systemd (Linux). En macOS habría que usar launchd." >&2
  exit 1
fi

if [[ "${1:-}" == "--uninstall" ]]; then
  systemctl --user disable --now "$NOMBRE.service" 2>/dev/null || true
  rm -f "$ARCHIVO_SERVICIO"
  rm -rf "$DIR_INSTALL/venv" "$DIR_INSTALL/__pycache__" "$DIR_ANTIGUO"
  # Si el instalador se ejecuta desde el propio directorio (repo clonado ahí),
  # el código se conserva: solo se borra la copia instalada.
  if [[ "$DIR_ORIGEN" != "$DIR_INSTALL" ]]; then
    rm -f "$DIR_INSTALL/youtube_transcript_server.py"
    rmdir "$DIR_INSTALL" 2>/dev/null || true   # solo si ha quedado vacío
  fi
  systemctl --user daemon-reload
  echo "Desinstalado: servicio y entorno virtual eliminados."
  exit 0
fi

command -v python3 >/dev/null || { echo "Error: falta python3." >&2; exit 1; }
[[ -f "$ORIGEN" ]] || { echo "Error: no encuentro $ORIGEN (debe estar junto a installer.sh)." >&2; exit 1; }

echo "→ Instalando en $DIR_INSTALL"
mkdir -p "$DIR_INSTALL" "$DIR_SERVICIO"
if [[ ! -x "$DIR_INSTALL/venv/bin/python" ]]; then
  python3 -m venv "$DIR_INSTALL/venv" || {
    echo "Error creando el venv. En Debian/Ubuntu: sudo apt install python3-venv" >&2; exit 1; }
fi

echo "→ Instalando dependencias (mcp<2, yt-dlp[default], deno)"
"$DIR_INSTALL/venv/bin/pip" install --quiet --upgrade pip
# yt-dlp[default] incluye yt-dlp-ejs; el paquete "deno" trae el runtime JavaScript
# que YouTube exige, sin instalar nada en el sistema.
"$DIR_INSTALL/venv/bin/pip" install --quiet --upgrade "mcp[cli]<2" "yt-dlp[default]" deno
echo "  $("$DIR_INSTALL/venv/bin/deno" --version | head -1)"

# Si el repo ya está clonado en $DIR_INSTALL, origen y destino son el mismo archivo
[[ "$ORIGEN" -ef "$DIR_INSTALL/youtube_transcript_server.py" ]] \
  || cp "$ORIGEN" "$DIR_INSTALL/youtube_transcript_server.py"

echo "→ Creando servicio de usuario"
cat > "$ARCHIVO_SERVICIO" <<UNIT
[Unit]
Description=Servidor MCP de transcripciones de YouTube (Streamable HTTP)
After=network-online.target

[Service]
Environment=YT_MCP_HOST=$HOST
Environment=YT_MCP_PORT=$PORT
ExecStart=$DIR_INSTALL/venv/bin/python $DIR_INSTALL/youtube_transcript_server.py
Restart=always
RestartSec=5
# Relanza el servicio cada 7 días: al arrancar, el servidor actualiza yt-dlp
RuntimeMaxSec=7d

[Install]
WantedBy=default.target
UNIT

systemctl --user daemon-reload
systemctl --user enable "$NOMBRE.service" >/dev/null
systemctl --user restart "$NOMBRE.service"

# Que arranque al iniciar el equipo, sin necesidad de abrir sesión
if ! loginctl enable-linger "${USER:-$(id -un)}" 2>/dev/null; then
  echo "Aviso: no pude activar 'linger'. Para que arranque sin sesión abierta: sudo loginctl enable-linger ${USER:-$(id -un)}"
fi

sleep 2
if systemctl --user is-active --quiet "$NOMBRE.service"; then
  if [[ -d "$DIR_ANTIGUO" ]]; then
    rm -rf "$DIR_ANTIGUO"
    echo "→ Eliminada la instalación antigua en $DIR_ANTIGUO"
  fi
  # Versión intermedia: venv y servidor directamente en ~/IA/MCP (otros archivos se respetan)
  if [[ -f "$DIR_INTERMEDIO/youtube_transcript_server.py" ]]; then
    rm -rf "$DIR_INTERMEDIO/venv" "$DIR_INTERMEDIO/__pycache__"
    [[ "$DIR_ORIGEN" == "$DIR_INTERMEDIO" ]] || rm -f "$DIR_INTERMEDIO/youtube_transcript_server.py"
    echo "→ Eliminada la instalación anterior en $DIR_INTERMEDIO"
  fi
  echo
  echo "✔ Servicio activo en  http://$HOST:$PORT/mcp"
  echo "  Estado:  systemctl --user status $NOMBRE"
  echo "  Logs:    journalctl --user -u $NOMBRE -f"
  echo "  Actualizar ahora:  systemctl --user restart $NOMBRE   (actualiza yt-dlp al arrancar)"
  echo "  Se relanza solo cada 7 días; cambia RuntimeMaxSec en $ARCHIVO_SERVICIO si quieres otro intervalo."
else
  echo "✘ El servicio no arrancó. Revisa: journalctl --user -u $NOMBRE -e" >&2
  exit 1
fi
