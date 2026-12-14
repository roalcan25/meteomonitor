"""Cliente HTTP de la API pública Open-Meteo (geocoding y forecast)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import requests

from ..models import City, Reading
from .base import WeatherProvider

HISTORY_HOURS = 24
_VARIABLES = "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code"


class OpenMeteoClient(WeatherProvider):
    """Implementación de WeatherProvider sobre Open-Meteo (gratuita, sin clave)."""

    def __init__(
        self,
        geocoding_url: str,
        forecast_url: str,
        timeout: float = 5.0,
        session: requests.Session | None = None,
    ) -> None:
        self._geocoding_url = geocoding_url
        self._forecast_url = forecast_url
        self._timeout = timeout
        self._session = session or requests.Session()
        self._session.headers.update({"User-Agent": "MeteoMonitor/1.0"})

    # --- WeatherProvider ---------------------------------------------------

    def search_cities(self, query: str, limit: int = 10) -> list[City]:
        data = self._get_json(
            self._geocoding_url,
            {"name": query, "count": limit, "language": "es", "format": "json"},
            "el servicio de búsqueda de ciudades",
        )
        # Sin coincidencias Open-Meteo omite la clave "results"; si existe, tiene que ser una lista.
        items = data.get("results", [])
        if not isinstance(items, list):
            raise ConnectionError("Respuesta inesperada del servicio de búsqueda de ciudades.")
        try:
            cities = [city for city in map(self._parse_city, items) if city is not None]
        except (AttributeError, TypeError) as exc:
            raise ConnectionError(
                "Respuesta inesperada del servicio de búsqueda de ciudades."
            ) from exc
        return cities[:limit]

    def get_weather(self, city: City) -> tuple[Reading, list[Reading]]:
        data = self._get_json(
            self._forecast_url,
            {
                "latitude": city.latitude,
                "longitude": city.longitude,
                "current": _VARIABLES,
                "hourly": _VARIABLES,
                "past_days": 1,
                "forecast_days": 1,
                "timeformat": "unixtime",
                "wind_speed_unit": "kmh",
            },
            "el servicio meteorológico",
        )
        try:
            current = self._parse_current(data["current"])
            history = self._parse_hourly(data["hourly"], current.observed_at)
        except (KeyError, TypeError, ValueError, IndexError, AttributeError) as exc:
            raise ConnectionError("Respuesta inesperada del servicio meteorológico.") from exc
        return current, history

    # --- Auxiliares ----------------------------------------------------------

    def _get_json(self, url: str, params: dict[str, Any], what: str) -> dict[str, Any]:
        """GET con timeout; cualquier fallo se convierte en ConnectionError."""
        try:
            response = self._session.get(url, params=params, timeout=self._timeout)
            response.raise_for_status()
        except requests.Timeout as exc:
            raise ConnectionError(
                f"Tiempo de espera agotado ({self._timeout:g} s) al consultar {what}."
            ) from exc
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else "?"
            raise ConnectionError(f"{what.capitalize()} respondió con error HTTP {status}.") from exc
        except requests.RequestException as exc:
            raise ConnectionError(f"No se pudo conectar con {what}.") from exc
        try:
            data = response.json()
        except ValueError as exc:  # JSON inválido (también lo es requests.JSONDecodeError)
            raise ConnectionError(f"{what.capitalize()} devolvió una respuesta no válida (no es JSON).") from exc
        if not isinstance(data, dict):
            raise ConnectionError(f"{what.capitalize()} devolvió una respuesta inesperada.")
        return data

    @staticmethod
    def _parse_city(item: dict[str, Any]) -> City | None:
        """Convierte un resultado de geocoding; descarta los incompletos (sin nombre o coordenadas)."""
        try:
            name = item["name"]
            if name is None or not str(name).strip():
                return None
            return City(
                name=str(name),
                country=str(item.get("country") or ""),
                admin1=item.get("admin1") or None,
                latitude=float(item["latitude"]),
                longitude=float(item["longitude"]),
                timezone=str(item.get("timezone") or "UTC"),
            )
        except (KeyError, TypeError, ValueError):
            return None

    @staticmethod
    def _utc(timestamp: int | float) -> datetime:
        return datetime.fromtimestamp(timestamp, tz=timezone.utc)

    def _parse_current(self, block: dict[str, Any]) -> Reading:
        return Reading(
            observed_at=self._utc(block["time"]),
            temperature=float(block["temperature_2m"]),
            apparent_temperature=float(block["apparent_temperature"]),
            humidity=float(block["relative_humidity_2m"]),
            wind_speed=float(block["wind_speed_10m"]),
            weather_code=int(block["weather_code"]),
            source="current",
        )

    def _parse_hourly(self, block: dict[str, Any], now: datetime) -> list[Reading]:
        """Lecturas por horas de las últimas 24 h (sin previsión futura).

        Open-Meteo devuelve ayer y hoy completos; se descartan las horas
        posteriores a la lectura actual y las anteriores a 24 h. Las horas con
        algún dato nulo se omiten.
        """
        since = now - timedelta(hours=HISTORY_HOURS)
        readings: list[Reading] = []
        for i, ts in enumerate(block["time"]):
            instant = self._utc(ts)
            if not since <= instant <= now:
                continue
            values = [
                block[key][i]
                for key in (
                    "temperature_2m",
                    "apparent_temperature",
                    "relative_humidity_2m",
                    "wind_speed_10m",
                    "weather_code",
                )
            ]
            if any(v is None for v in values):
                continue
            temp, apparent, humidity, wind, code = values
            readings.append(
                Reading(
                    observed_at=instant,
                    temperature=float(temp),
                    apparent_temperature=float(apparent),
                    humidity=float(humidity),
                    wind_speed=float(wind),
                    weather_code=int(code),
                    source="hourly",
                )
            )
        readings.sort(key=lambda r: r.observed_at)
        return readings
