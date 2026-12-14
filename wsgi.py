"""Punto de entrada de MeteoMonitor.

- En local:   python wsgi.py           (http://127.0.0.1:8000 por defecto)
- Con WSGI:   gunicorn "meteomonitor:create_app()"   o   gunicorn wsgi:app
"""

from __future__ import annotations

import sys

from meteomonitor import create_app
from meteomonitor.config import Config


def main() -> int:
    try:
        config = Config.from_env()
    except ValueError as exc:
        print(f"Error de configuración: {exc}", file=sys.stderr)
        return 1
    app = create_app(config)
    app.run(host=config.host, port=config.port, debug=config.debug)
    return 0


if __name__ == "__main__":
    sys.exit(main())
else:
    # Importado por un servidor WSGI (p. ej. gunicorn wsgi:app).
    app = create_app()
