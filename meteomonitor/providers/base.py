"""Interfaz común de los proveedores de datos meteorológicos."""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..models import City, Reading


class WeatherProvider(ABC):
    """Contrato que cumplen OpenMeteoClient y (iteración 6) DemoWeatherClient.

    Cualquier fallo del proveedor (red, HTTP, formato inesperado) se señala con
    ``ConnectionError`` y un mensaje claro; el resto de la app solo conoce esa
    excepción.
    """

    @abstractmethod
    def search_cities(self, query: str, limit: int = 10) -> list[City]:
        """Busca ciudades por nombre (resultados en español, como máximo ``limit``).

        Devuelve una lista vacía si no hay coincidencias.
        """

    @abstractmethod
    def get_weather(self, city: City) -> tuple[Reading, list[Reading]]:
        """Devuelve ``(lectura_actual, histórico_últimas_24h)`` en una sola llamada.

        El histórico va ordenado de más antiguo a más reciente y solo contiene
        instantes ya pasados (no previsión).
        """
