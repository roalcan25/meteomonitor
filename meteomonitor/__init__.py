"""MeteoMonitor: visualizador del tiempo en tiempo real (Open-Meteo)."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Callable

from flask import Flask

from .config import Config
from .controller import DashboardController
from .providers.base import WeatherProvider
from .providers.demo import DemoWeatherClient
from .providers.open_meteo import OpenMeteoClient
from .repository import ReadingRepository
from .service import WeatherService


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _configure_logging() -> None:
    """Muestra los logs INFO de la app (p. ej. cada llamada a la API) en la consola.

    Solo añade un manejador si nadie lo ha configurado antes (idempotente).
    """
    package_logger = logging.getLogger(__name__)
    package_logger.setLevel(logging.INFO)
    if not package_logger.handlers and not logging.getLogger().handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("[%(asctime)s] %(levelname)s en %(name)s: %(message)s"))
        package_logger.addHandler(handler)


def create_app(
    config: Config | None = None,
    provider: WeatherProvider | None = None,
    repository: ReadingRepository | None = None,
    now: Callable[[], datetime] | None = None,
) -> Flask:
    """Application factory: compone las dependencias y devuelve la app Flask.

    Si no se pasa ``config`` se lee de las variables de entorno (todas con
    valor por defecto). Los demás argumentos permiten inyectar otra
    implementación (proveedor, repositorio, reloj). Por defecto se usan la hora
    UTC del sistema, un ReadingRepository sobre la BD configurada (demo.db en
    modo demo) y, como proveedor, DemoWeatherClient si ``METEOMONITOR_DEMO`` está
    activo u OpenMeteoClient en caso contrario. Es el único punto donde se
    decide qué implementación concreta se usa.
    """
    config = config or Config.from_env()
    _configure_logging()
    clock = now or _utc_now
    if provider is None:
        if config.demo:
            provider = DemoWeatherClient(clock)
        else:
            provider = OpenMeteoClient(
                geocoding_url=config.geocoding_url,
                forecast_url=config.forecast_url,
                timeout=config.http_timeout,
            )
    repository = repository or ReadingRepository(config.active_db_path)
    repository.init_schema()  # crea la BD y las tablas si no existen
    service = WeatherService(
        provider,
        repository,
        clock,
        cache_ttl=timedelta(seconds=config.cache_ttl_seconds),
        retention=timedelta(days=config.retention_days),
    )

    app = Flask(__name__)
    app.json.ensure_ascii = False  # tildes y "°" legibles en las respuestas JSON
    app.json.sort_keys = False
    app.config["METEOMONITOR"] = config

    controller = DashboardController(config, service)
    app.register_blueprint(controller.blueprint)

    return app
