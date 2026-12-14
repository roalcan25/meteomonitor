"""MeteoMonitor: visualizador del tiempo en tiempo real (Open-Meteo)."""

from __future__ import annotations

from flask import Flask

from .config import Config
from .controller import DashboardController
from .providers.base import WeatherProvider
from .providers.open_meteo import OpenMeteoClient


def create_app(config: Config | None = None, provider: WeatherProvider | None = None) -> Flask:
    """Application factory: compone las dependencias y devuelve la app Flask.

    Si no se pasa ``config`` se lee de las variables de entorno (todas con
    valor por defecto). Si no se pasa ``provider`` se usa OpenMeteoClient (el
    proveedor demo se añadirá en la iteración 6). Es el único punto donde se
    decide qué implementación concreta se usa de cada dependencia.
    """
    config = config or Config.from_env()
    provider = provider or OpenMeteoClient(
        geocoding_url=config.geocoding_url,
        forecast_url=config.forecast_url,
        timeout=config.http_timeout,
    )

    app = Flask(__name__)
    app.json.ensure_ascii = False  # tildes y "°" legibles en las respuestas JSON
    app.json.sort_keys = False
    app.config["METEOMONITOR"] = config

    controller = DashboardController(config, provider)
    app.register_blueprint(controller.blueprint)

    return app
