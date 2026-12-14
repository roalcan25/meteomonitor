"""Proveedor del modo demo: datos sintéticos y deterministas, sin ninguna llamada de red.

Las ciudades salen de un JSON local. Cada una tiene un clima base (temperatura
media, amplitud diaria, humedad y viento); a partir de él se genera un ciclo
día/noche más un ligero ruido que depende solo de la ciudad y del instante, de
modo que los mismos instantes dan siempre los mismos valores. Tres ciudades
tienen valores altos (Sevilla y Dubái, calor; Tarifa, viento) para que las
alertas se vean.
"""

from __future__ import annotations

import json
import math
import random
import unicodedata
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from ..models import City, Reading
from .base import WeatherProvider

DEFAULT_CITIES_PATH = Path(__file__).resolve().parent.parent / "data" / "demo_cities.json"
DEFAULT_CLIMATE = {"temperature": 15.0, "amplitude": 6.0, "humidity": 60.0, "wind": 12.0}
HISTORY_HOURS = 24


def _normalize(text: str) -> str:
    """Minúsculas y sin tildes, para buscar «malaga» y encontrar «Málaga»."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _key(city: City) -> str:
    return f"{city.latitude:.4f},{city.longitude:.4f}"


class DemoWeatherClient(WeatherProvider):
    """Implementación de WeatherProvider que no sale a la red."""

    def __init__(self, now: Callable[[], datetime], cities_path: Path | str = DEFAULT_CITIES_PATH) -> None:
        self._now = now
        self._cities: list[City] = []
        self._climates: dict[str, dict[str, float]] = {}
        for entry in json.loads(Path(cities_path).read_text(encoding="utf-8")):
            city = City(
                name=entry["name"],
                country=entry["country"],
                admin1=entry.get("admin1"),
                latitude=entry["latitude"],
                longitude=entry["longitude"],
                timezone=entry["timezone"],
            )
            self._cities.append(city)
            self._climates[_key(city)] = entry["climate"]

    def search_cities(self, query: str, limit: int = 10) -> list[City]:
        needle = _normalize(query.strip())
        matches = [c for c in self._cities if needle in _normalize(c.name)]
        matches.sort(key=lambda c: not _normalize(c.name).startswith(needle))  # primero los que empiezan así
        return [replace(c) for c in matches[:limit]]

    def get_weather(self, city: City) -> tuple[Reading, list[Reading]]:
        """Lectura actual (redondeada a 15 min) y 24 lecturas horarias hasta la hora actual."""
        now = self._now()
        climate = self._climates.get(_key(city), DEFAULT_CLIMATE)
        current_at = now.replace(minute=now.minute - now.minute % 15, second=0, microsecond=0)
        last_hour = current_at.replace(minute=0)
        history = [
            self._reading(city, climate, last_hour - timedelta(hours=back), "hourly")
            for back in range(HISTORY_HOURS - 1, -1, -1)
        ]
        return self._reading(city, climate, current_at, "current"), history

    @staticmethod
    def _reading(city: City, climate: dict[str, float], instant: datetime, source: str) -> Reading:
        seconds = int(instant.timestamp())
        hour_noise = random.Random(f"{_key(city)}:h{seconds // 3600}")
        day_shift = random.Random(f"{_key(city)}:d{seconds // 86400}").uniform(-2, 2)
        # Hora solar aproximada por la longitud (evita depender de la base de datos de zonas horarias).
        solar_hour = (instant.hour + instant.minute / 60 + city.longitude / 15) % 24
        cycle = climate["amplitude"] * math.sin(2 * math.pi * (solar_hour - 9) / 24)  # máximo a las 15 h
        temperature = climate["temperature"] + cycle + day_shift + hour_noise.uniform(-0.6, 0.6)
        humidity = climate["humidity"] - 2 * (temperature - climate["temperature"]) + hour_noise.uniform(-4, 4)
        humidity = min(100.0, max(15.0, humidity))
        wind = max(0.0, climate["wind"] * (1 + hour_noise.uniform(-0.15, 0.15)))
        if humidity >= 90:
            code = 61  # lluvia ligera
        elif humidity >= 80:
            code = 3  # nublado
        elif humidity >= 65:
            code = 2  # parcialmente nublado
        elif humidity >= 45:
            code = 1  # mayormente despejado
        else:
            code = 0  # despejado
        return Reading(
            observed_at=instant,
            temperature=round(temperature, 1),
            apparent_temperature=round(temperature - 0.08 * wind, 1),
            humidity=round(humidity),
            wind_speed=round(wind, 1),
            weather_code=code,
            source=source,
        )
