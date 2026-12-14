"""MeteoMonitor: visualizador del tiempo en tiempo real (Open-Meteo)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable

from flask import Flask

from .config import Config
from .controller import DashboardController
from .providers.base import WeatherProvider
from .providers.open_meteo import OpenMeteoClient
from .repository import ReadingRepository
from .service import WeatherService


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def create_app(
    config: Config | None = None,
    provider: WeatherProvider | None = None,
    repository: ReadingRepository | None = None,
    now: Callable[[], datetime] | None = None,
) -> Flask:
    """Application factory: compone las dependencias y devuelve la app Flask.

    Si no se pasa ``config`` se lee de las variables de entorno (todas con
    valor por defecto). Los demás argumentos permiten inyectar otra
    implementación (proveedor, repositorio, reloj); por defecto se usan
    OpenMeteoClient (el proveedor demo llega en la iteración 6), un
    ReadingRepository sobre la BD configurada y la hora UTC del sistema.
    Es el único punto donde se decide qué implementación concreta se usa.
    """
    config = config or Config.from_env()
    provider = provider or OpenMeteoClient(
        geocoding_url=config.geocoding_url,
        forecast_url=config.forecast_url,
        timeout=config.http_timeout,
    )
    repository = repository or ReadingRepository(config.active_db_path)
    repository.init_schema()  # crea la BD y las tablas si no existen
    service = WeatherService(provider, repository, now or _utc_now)

    app = Flask(__name__)
    app.json.ensure_ascii = False  # tildes y "°" legibles en las respuestas JSON
    app.json.sort_keys = False
    app.config["METEOMONITOR"] = config

    controller = DashboardController(config, service)
    app.register_blueprint(controller.blueprint)

    return app
