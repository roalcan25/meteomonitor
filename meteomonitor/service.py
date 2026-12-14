"""Capa de negocio de MeteoMonitor.

``WeatherService`` coordina el proveedor de datos y el repositorio: favoritas,
caché por TTL, resiliencia ante fallos de la API, histórico, retención y
evaluación de alertas. Recibe sus dependencias por constructor (proveedor,
repositorio y reloj) para poder sustituirlas sin tocar la clase.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Callable

from .models import AlertRule, City, Reading
from .providers.base import WeatherProvider
from .repository import ReadingRepository

SEARCH_LIMIT = 10

logger = logging.getLogger(__name__)


class WeatherService:
    """Casos de uso de la aplicación (sin HTTP ni SQL)."""

    def __init__(
        self,
        provider: WeatherProvider,
        repository: ReadingRepository,
        now: Callable[[], datetime],
        cache_ttl: timedelta,
        retention: timedelta,
    ) -> None:
        self._provider = provider
        self._repository = repository
        self._now = now
        self._cache_ttl = cache_ttl
        self._retention = retention

    # --- Búsqueda y favoritas ------------------------------------------------

    def search_cities(self, query: str) -> list[City]:
        """Busca ciudades por nombre. Propaga ``ConnectionError`` si falla el proveedor."""
        return self._provider.search_cities(query, SEARCH_LIMIT)

    def add_favorite(self, city: City) -> tuple[City, bool]:
        """Guarda la ciudad como favorita y carga sus últimas 24 h de histórico.

        Devuelve ``(ciudad_con_id, creada)``; si ya era favorita no hace nada más
        y ``creada`` es ``False``. Si la API falla al cargar el histórico, la
        ciudad se guarda igualmente y se registra un aviso.
        """
        saved, created = self._repository.add_city(city, self._now())
        if not created:
            return saved, False
        try:
            current, history = self._fetch(saved)
        except ConnectionError as exc:
            logger.warning("Ciudad %s guardada sin histórico inicial: %s", saved.display_name(), exc)
            return saved, True
        self._store(saved.id, history + [current])
        return saved, True

    def remove_favorite(self, city_id: int) -> bool:
        """Elimina una favorita con sus lecturas y reglas. ``False`` si no existe."""
        return self._repository.delete_city(city_id)

    def list_favorites(self) -> list[City]:
        return self._repository.list_cities()

    # --- Panel e histórico ---------------------------------------------------

    def get_dashboard(self) -> list[dict]:
        """Estado actual de cada favorita.

        Cada elemento es un diccionario con ``city``, ``reading`` (o ``None``),
        ``source`` (``cache``, ``api``, ``stored`` o ``none``), ``offline`` y
        ``triggered_rules`` (las reglas que la lectura cumple). Nunca lanza por
        un fallo de la API.
        """
        rules = self._repository.list_rules()
        items = []
        for city in self._repository.list_cities():
            reading, source = self._current_reading(city)
            triggered = []
            if reading is not None:
                triggered = [r for r in rules if r.applies_to(city.id) and r.is_triggered(reading)]
            items.append(
                {
                    "city": city,
                    "reading": reading,
                    "source": source,
                    "offline": source in ("stored", "none"),
                    "triggered_rules": triggered,
                }
            )
        self._purge_old()
        return items

    def get_history(self, city_id: int, hours: int) -> list[Reading] | None:
        """Lecturas guardadas de las últimas ``hours`` horas, ordenadas por hora.

        Devuelve ``None`` si la ciudad no existe (y una lista vacía si no hay lecturas).
        """
        if self._repository.get_city(city_id) is None:
            return None
        since = self._now() - timedelta(hours=hours)
        return self._repository.get_readings_since(city_id, since)

    # --- Reglas de alerta ----------------------------------------------------

    def add_alert_rule(self, rule: AlertRule) -> AlertRule:
        """Guarda una regla. ``ValueError`` si apunta a una ciudad que no existe."""
        if rule.city_id is not None and self._repository.get_city(rule.city_id) is None:
            raise ValueError(f"No existe ninguna ciudad con id {rule.city_id}.")
        return self._repository.add_rule(rule, self._now())

    def list_alert_rules(self) -> list[AlertRule]:
        return self._repository.list_rules()

    def remove_alert_rule(self, rule_id: int) -> bool:
        return self._repository.delete_rule(rule_id)

    # --- Internos ------------------------------------------------------------

    def _current_reading(self, city: City) -> tuple[Reading | None, str]:
        """Lectura a mostrar para una ciudad y de dónde sale.

        - ``cache``: la última lectura se obtuvo hace menos del TTL; no se llama a la API.
        - ``api``: se llamó a la API, se guardó y se devuelve la lectura nueva.
        - ``stored``: la API falló; se devuelve la última lectura guardada.
        - ``none``: la API falló y no hay nada guardado.
        """
        latest = self._repository.get_latest_reading(city.id)
        if latest is not None and latest.fetched_at is not None:
            if self._now() - latest.fetched_at < self._cache_ttl:
                return latest, "cache"
        try:
            current, history = self._fetch(city)
        except ConnectionError as exc:
            logger.warning("API no disponible para %s: %s", city.display_name(), exc)
            return (latest, "stored") if latest is not None else (None, "none")
        self._store(city.id, history + [current])
        return self._repository.get_latest_reading(city.id), "api"

    def _fetch(self, city: City) -> tuple[Reading, list[Reading]]:
        """Única vía de llamada real a la API; la registra en el log (INFO)."""
        logger.info("Llamada a la API meteorológica para %s (id=%s)", city.display_name(), city.id)
        return self._provider.get_weather(city)

    def _store(self, city_id: int, readings: list[Reading]) -> None:
        """Guarda lecturas y purga las que superan la retención."""
        self._repository.save_readings(city_id, readings, self._now())
        self._purge_old()

    def _purge_old(self) -> None:
        deleted = self._repository.purge_readings_before(self._now() - self._retention)
        if deleted:
            logger.info("Purgadas %d lecturas anteriores a la retención", deleted)
