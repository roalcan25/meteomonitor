#!/usr/bin/env bash
# Prepara el entorno de pruebas: crea (o reutiliza) .venv, instala las dependencias
# de la app y de las pruebas, y descarga el navegador chromium de Playwright.
# Uso: ./scripts/setup_tests.sh        (con otro intérprete: PYTHON=python3.12 ./scripts/setup_tests.sh)
set -euo pipefail

cd "$(dirname "$0")/.."
PYTHON="${PYTHON:-python3}"
VENV=".venv"

if ! "$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
    echo "Error: se necesita Python 3.10 o superior (intérprete: $PYTHON)." >&2
    exit 1
fi

if [ -x "$VENV/bin/python" ]; then
    echo "==> Reutilizando el entorno virtual $VENV"
else
    echo "==> Creando el entorno virtual $VENV"
    "$PYTHON" -m venv "$VENV"
fi

echo "==> Instalando requirements.txt y requirements-dev.txt"
"$VENV/bin/python" -m pip install -r requirements.txt -r requirements-dev.txt

echo "==> Instalando chromium de Playwright (solo la primera vez descarga)"
"$VENV/bin/python" -m playwright install chromium

echo "==> Entorno listo. Prueba: ./scripts/run_tests.sh 'not e2e'"
