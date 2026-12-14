"""Dobles de prueba: reloj, proveedor y sesión HTTP falsos, más constructores de datos.

Aquí no hay lógica de la aplicación: solo datos controlados por la prueba y
contadores de llamadas, para que el resultado esperado salga del requisito y no
del código.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

from meteomonitor.models import City, Reading
from meteomonitor.providers.base import WeatherProvider

# Instante de partida de todas las pruebas: fijo, para que no dependan del reloj real.
START = datetime(2026, 12, 14, 12, 0, 0, tzinfo=timezone.utc)


# --- Constructores de datos ---------------------------------------------------

def make_city(
    name: str = "Valencia",
    country: str = "España",
    latitude: float = 39.4699,
    longitude: float = -0.3763,
    timezone: str = "Europe/Madrid",
    admin1: str | None = "Comunidad Valenciana",
    id: int | None = None,
) -> City:
    return City(
        name=name, country=country, latitude=latitude, longitude=longitude,
        timezone=timezone, admin1=admin1, id=id,
    )


def make_reading(
    observed_at: datetime = START,
    temperature: float = 20.0,
    apparent_temperature: float = 19.0,
    humidity: float = 50.0,
    wind_speed: float = 10.0,
    weather_code: int = 0,
    source: str = "current",
    **extra: Any,
) -> Reading:
    return Reading(
        observed_at=observed_at, temperature=temperature,
        apparent_temperature=apparent_temperature, humidity=humidity,
        wind_speed=wind_speed, weather_code=weather_code, source=source, **extra,
    )


def make_history(end: datetime = START, hours: int = 24, **values: Any) -> list[Reading]:
    """Lecturas horarias de las ``hours`` horas anteriores a ``end``, de más antigua a más reciente."""
    return [
        make_reading(end - timedelta(hours=back), source="hourly", **values)
        for back in range(hours, 0, -1)
    ]


# --- Reloj falso --------------------------------------------------------------

class FakeClock:
    """Reloj controlable. Se inyecta como ``now`` (se puede pasar ``clock.now`` o ``clock``)."""

    def __init__(self, start: datetime = START) -> None:
        self._now = self._checked(start)

    @staticmethod
    def _checked(value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("El reloj falso necesita un datetime con zona horaria (UTC).")
        return value

    def now(self) -> datetime:
        return self._now

    __call__ = now

    def set(self, value: datetime) -> None:
        self._now = self._checked(value)

    def advance(self, *, seconds: float = 0, minutes: float = 0, hours: float = 0, days: float = 0) -> datetime:
        self._now += timedelta(seconds=seconds, minutes=minutes, hours=hours, days=days)
        return self._now


# --- Proveedor falso ----------------------------------------------------------

def _key(city: City) -> tuple[float, float]:
    return round(city.latitude, 4), round(city.longitude, 4)


class FakeWeatherProvider(WeatherProvider):
    """Implementa ``WeatherProvider`` con datos programados y cuenta las llamadas.

    - ``cities``: lo que devuelve ``search_cities`` (recortado a ``limit``).
    - Sin programar nada, ``get_weather`` devuelve una lectura actual en el instante
      del reloj y 24 lecturas horarias anteriores (sin previsión futura).
    - ``set_weather(city, current, history)`` programa la respuesta de una ciudad.
    - ``fail()`` hace que toda llamada lance ``ConnectionError``; ``recover()`` lo quita.
    """

    def __init__(self, now=lambda: START, cities: list[City] | None = None) -> None:
        self._now = now
        self.cities: list[City] = list(cities or [])
        self.search_calls: list[tuple[str, int]] = []
        self.weather_calls: list[City] = []
        self._error: ConnectionError | None = None
        self._weather: dict[tuple[float, float], tuple[Reading, list[Reading]]] = {}

    @property
    def weather_call_count(self) -> int:
        return len(self.weather_calls)

    def fail(self, message: str = "API simulada caída") -> None:
        self._error = ConnectionError(message)

    def recover(self) -> None:
        self._error = None

    def set_weather(self, city: City, current: Reading, history: list[Reading] | None = None) -> None:
        self._weather[_key(city)] = (current, list(history or []))

    def search_cities(self, query: str, limit: int = 10) -> list[City]:
        self.search_calls.append((query, limit))
        if self._error is not None:
            raise self._error
        return [replace(city) for city in self.cities[:limit]]

    def get_weather(self, city: City) -> tuple[Reading, list[Reading]]:
        self.weather_calls.append(city)
        if self._error is not None:
            raise self._error
        if _key(city) in self._weather:
            current, history = self._weather[_key(city)]
            return current, list(history)
        now = self._now()
        return make_reading(now), make_history(now)


# --- Sesión HTTP falsa (para OpenMeteoClient) ----------------------------------

class FakeResponse:
    """Respuesta HTTP falsa. ``payload`` es el JSON; ``body`` es texto crudo (p. ej. JSON roto)."""

    def __init__(self, status_code: int = 200, payload: Any = None, body: str | None = None) -> None:
        self.status_code = status_code
        self._payload = payload
        self._body = body

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} Error simulado", response=self)

    def json(self) -> Any:
        if self._body is not None:
            return json.loads(self._body)  # lanza ValueError si no es JSON, como requests
        return self._payload


class FakeSession:
    """Sustituye a ``requests.Session``: devuelve en orden lo programado y guarda cada ``get``."""

    def __init__(self) -> None:
        self.headers: dict[str, str] = {}
        self.calls: list[dict[str, Any]] = []
        self._queue: list[FakeResponse | BaseException] = []

    def queue(self, *items: FakeResponse | BaseException) -> None:
        """Programa respuestas (``FakeResponse``) o excepciones que se lanzarán, una por llamada."""
        self._queue.extend(items)

    def respond_json(self, payload: Any, status: int = 200) -> None:
        self.queue(FakeResponse(status_code=status, payload=payload))

    def get(self, url: str, params: dict[str, Any] | None = None, timeout: float | None = None, **_: Any):
        self.calls.append({"url": url, "params": params, "timeout": timeout})
        if not self._queue:
            raise AssertionError("FakeSession: llamada sin respuesta programada.")
        item = self._queue.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item
