"""MeteoMonitor: visualizador del tiempo en tiempo real (Open-Meteo)."""

from __future__ import annotations

from flask import Flask

from .config import Config
from .controller import DashboardController


def create_app(config: Config | None = None) -> Flask:
    """Application factory: compone las dependencias y devuelve la app Flask.

    Si no se pasa ``config`` se lee de las variables de entorno (todas con
    valor por defecto). Es el único punto donde se decide qué implementación
    concreta se usa de cada dependencia.
    """
    config = config or Config.from_env()

    app = Flask(__name__)
    app.json.ensure_ascii = False  # tildes y "°" legibles en las respuestas JSON
    app.json.sort_keys = False
    app.config["METEOMONITOR"] = config

    controller = DashboardController(config)
    app.register_blueprint(controller.blueprint)

    return app
