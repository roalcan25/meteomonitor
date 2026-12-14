"""Configuración de MeteoMonitor leída de variables de entorno.

Todas las variables son opcionales: si no se definen se usan valores por
defecto pensados para ejecutar la aplicación en local sin configurar nada.
Las rutas relativas se resuelven respecto a la carpeta raíz de la app
(la que contiene ``wsgi.py``), no respecto al directorio de trabajo.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

APP_ROOT = Path(__file__).resolve().parent.parent

PREFIX = "METEOMONITOR_"

DEFAULTS: dict[str, str] = {
    "DB_PATH": "instance/meteomonitor.db",
    "DEMO": "0",
    "DEMO_DB_PATH": "instance/demo.db",
    "DEMO_FAIL": "0",
    "REFRESH_SECONDS": "300",
    "CACHE_TTL_SECONDS": "600",
    "RETENTION_DAYS": "7",
    "HTTP_TIMEOUT": "5",
    "GEOCODING_URL": "https://geocoding-api.open-meteo.com/v1/search",
    "FORECAST_URL": "https://api.open-meteo.com/v1/forecast",
    "HOST": "127.0.0.1",
    "PORT": "8000",
    "DEBUG": "0",
}

_TRUE_VALUES = {"1", "true", "yes", "on", "si", "sí"}
_FALSE_VALUES = {"0", "false", "no", "off", ""}


@dataclass(frozen=True)
class Config:
    """Parámetros de ejecución de la aplicación (inmutables)."""

    db_path: Path
    demo: bool
    demo_db_path: Path
    demo_fail: bool
    refresh_seconds: int
    cache_ttl_seconds: int
    retention_days: int
    http_timeout: float
    geocoding_url: str
    forecast_url: str
    host: str
    port: int
    debug: bool

    @property
    def active_db_path(self) -> Path:
        """Ruta de la BD que se usa según el modo (normal o demo)."""
        return self.demo_db_path if self.demo else self.db_path

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Config":
        """Construye la configuración a partir de ``env`` (por defecto ``os.environ``).

        Lanza ``ValueError`` con un mensaje en español si algún valor no es válido.
        """
        e = os.environ if env is None else env
        return cls(
            db_path=_path(e, "DB_PATH"),
            demo=_boolean(e, "DEMO"),
            demo_db_path=_path(e, "DEMO_DB_PATH"),
            demo_fail=_boolean(e, "DEMO_FAIL"),
            refresh_seconds=_integer(e, "REFRESH_SECONDS", 10, 86_400),
            cache_ttl_seconds=_integer(e, "CACHE_TTL_SECONDS", 0, 86_400),
            retention_days=_integer(e, "RETENTION_DAYS", 1, 365),
            http_timeout=_number(e, "HTTP_TIMEOUT", 0.5, 60.0),
            geocoding_url=_url(e, "GEOCODING_URL"),
            forecast_url=_url(e, "FORECAST_URL"),
            host=_text(e, "HOST"),
            port=_integer(e, "PORT", 1, 65_535),
            debug=_boolean(e, "DEBUG"),
        )


# --- Lectura y validación de variables METEOMONITOR_* ---------------------

def _raw(env: Mapping[str, str], key: str) -> str:
    return env.get(PREFIX + key, DEFAULTS[key]).strip()


def _error(key: str, value: str, expected: str) -> ValueError:
    return ValueError(f"Variable {PREFIX}{key}={value!r} no válida: {expected}.")


def _text(env: Mapping[str, str], key: str) -> str:
    value = _raw(env, key)
    if not value:
        raise _error(key, value, "no puede estar vacía")
    return value


def _boolean(env: Mapping[str, str], key: str) -> bool:
    value = _raw(env, key).lower()
    if value in _TRUE_VALUES:
        return True
    if value in _FALSE_VALUES:
        return False
    raise _error(key, value, "debe ser 1/0, true/false, yes/no u on/off")


def _integer(env: Mapping[str, str], key: str, minimum: int, maximum: int) -> int:
    value = _raw(env, key)
    try:
        number = int(value)
    except ValueError:
        number = None
    if number is None or not minimum <= number <= maximum:
        raise _error(key, value, f"debe ser un entero entre {minimum} y {maximum}")
    return number


def _number(env: Mapping[str, str], key: str, minimum: float, maximum: float) -> float:
    value = _raw(env, key)
    try:
        number = float(value)
    except ValueError:
        number = None
    if number is None or not minimum <= number <= maximum:
        raise _error(key, value, f"debe ser un número entre {minimum} y {maximum}")
    return number


def _url(env: Mapping[str, str], key: str) -> str:
    value = _raw(env, key)
    if not value.startswith(("http://", "https://")):
        raise _error(key, value, "debe empezar por http:// o https://")
    return value


def _path(env: Mapping[str, str], key: str) -> Path:
    path = Path(_text(env, key)).expanduser()
    return path if path.is_absolute() else APP_ROOT / path
