#!/usr/bin/env bash
# Ejecuta las pruebas y guarda la salida en docs/evidencias/.
# Uso:
#   ./scripts/run_tests.sh                    # toda la suite
#   ./scripts/run_tests.sh unit               # un marcador (unit, integration, e2e)
#   ./scripts/run_tests.sh 'not e2e'          # una expresión de marcadores
#   ./scripts/run_tests.sh e2e --headed       # el resto de argumentos van a pytest
# El log se guarda en docs/evidencias/pytest_<marcador>.log (o en $LOG_FILE si se define),
# sin rutas del equipo: la ruta del repositorio se sustituye por "." y la carpeta personal por "~".
# Devuelve el código de salida de pytest.
set -uo pipefail

cd "$(dirname "$0")/.."
PYTHON=".venv/bin/python"
if [ ! -x "$PYTHON" ]; then
    echo "No existe .venv: ejecuta antes ./scripts/setup_tests.sh" >&2
    exit 2
fi

MARKER="${1:-}"
[ $# -gt 0 ] && shift

mkdir -p docs/evidencias
if [ -n "$MARKER" ]; then
    NAME="$(printf '%s' "$MARKER" | tr -c 'A-Za-z0-9\n' '_')"
else
    NAME="todas"
fi
LOG="${LOG_FILE:-docs/evidencias/pytest_${NAME}.log}"

ARGS=()
[ -n "$MARKER" ] && ARGS=(-m "$MARKER")

# Los logs se publican en el repositorio: se sustituye la ruta del repositorio por "."
# (y la carpeta personal por "~") antes de mostrarlos y guardarlos.
escapar() { printf '%s' "$1" | sed -e 's/[][\.*^$|/&]/\\&/g'; }
ROOT_REAL="$(pwd -P)"
ROOT_LOGICA="$(pwd)"
SED_ARGS=(-e "s|$(escapar "$ROOT_REAL")|.|g")
[ "$ROOT_LOGICA" != "$ROOT_REAL" ] && SED_ARGS+=(-e "s|$(escapar "$ROOT_LOGICA")|.|g")
[ -n "${HOME:-}" ] && SED_ARGS+=(-e "s|$(escapar "$HOME")|~|g")

"$PYTHON" -m pytest ${ARGS[@]+"${ARGS[@]}"} "$@" 2>&1 | sed "${SED_ARGS[@]}" | tee "$LOG"
STATUS=${PIPESTATUS[0]}
echo "Salida guardada en $LOG (código de salida de pytest: $STATUS)"
exit "$STATUS"
