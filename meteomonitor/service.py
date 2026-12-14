"""Capa de negocio de MeteoMonitor.

``WeatherService`` coordina el proveedor de datos y el repositorio. Recibe sus
dependencias por constructor (proveedor, repositorio y reloj) para poder
sustituirlas sin tocar la clase.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Callable

from .models import City
from .providers.base import WeatherProvider
from .repository import ReadingRepository

SEARCH_LIMIT = 10

logger = logging.getLogger(__name__)


class WeatherService:
    """Búsqueda de ciudades y gestión de favoritas (iteración 3)."""

    def __init__(
        self,
        provider: WeatherProvider,
        repository: ReadingRepository,
        now: Callable[[], datetime],
    ) -> None:
        self._provider = provider
        self._repository = repository
        self._now = now

    def search_cities(self, query: str) -> list[City]:
        """Busca ciudades por nombre. Propaga ``ConnectionError`` si falla el proveedor."""
        return self._provider.search_cities(query, SEARCH_LIMIT)

    def add_favorite(self, city: City) -> tuple[City, bool]:
        """Guarda la ciudad como favorita y carga sus últimas 24 h de histórico.

        Devuelve ``(ciudad_con_id, creada)``; si ya era favorita no hace nada más
        y ``creada`` es ``False``. Si el proveedor falla al cargar el histórico, la
        ciudad se guarda igualmente y las lecturas irán llegando más adelante.
        """
        saved, created = self._repository.add_city(city, self._now())
        if not created:
            return saved, False
        try:
            current, history = self._provider.get_weather(saved)
        except ConnectionError as exc:
            logger.warning("Ciudad %s guardada sin histórico inicial: %s", saved.display_name(), exc)
            return saved, True
        self._repository.save_readings(saved.id, history + [current], self._now())
        return saved, True

    def remove_favorite(self, city_id: int) -> bool:
        """Elimina una favorita con sus lecturas. ``False`` si no existe."""
        return self._repository.delete_city(city_id)

    def list_favorites(self) -> list[City]:
        return self._repository.list_cities()
