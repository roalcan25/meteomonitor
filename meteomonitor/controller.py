"""Capa de presentación HTTP: rutas Flask de MeteoMonitor.

El controlador solo traduce peticiones HTTP a llamadas de las capas inferiores
y sus resultados a JSON/HTML. No contiene lógica de negocio ni SQL.
"""

from __future__ import annotations

from dataclasses import asdict

from flask import Blueprint, current_app, jsonify, render_template, request

from .config import Config
from .providers.base import WeatherProvider

SEARCH_MIN_CHARS = 2
SEARCH_MAX_CHARS = 100
SEARCH_LIMIT = 10


class DashboardController:
    """Expone la página única y la API JSON mediante un Blueprint de Flask.

    Recibe sus dependencias por constructor (no las crea). En la iteración 2 la
    búsqueda de ciudades usa directamente el proveedor; a partir de la
    iteración 3 pasará por WeatherService.
    """

    def __init__(self, config: Config, provider: WeatherProvider) -> None:
        self._config = config
        self._provider = provider
        self.blueprint = Blueprint("dashboard", __name__)
        self._register_routes()

    def _register_routes(self) -> None:
        bp = self.blueprint
        bp.add_url_rule("/", view_func=self.index, methods=["GET"])
        bp.add_url_rule("/health", view_func=self.health, methods=["GET"])
        bp.add_url_rule("/api/status", view_func=self.status, methods=["GET"])
        bp.add_url_rule("/api/cities/search", view_func=self.search, methods=["GET"])

    def index(self):
        return render_template(
            "index.html",
            demo=self._config.demo,
            refresh_seconds=self._config.refresh_seconds,
        )

    def health(self):
        return jsonify(status="ok")

    def status(self):
        return jsonify(
            demo=self._config.demo,
            refresh_seconds=self._config.refresh_seconds,
        )

    def search(self):
        query = request.args.get("q", "").strip()
        if len(query) < SEARCH_MIN_CHARS:
            return self._error(
                f"Escribe al menos {SEARCH_MIN_CHARS} caracteres para buscar una ciudad.", 400
            )
        if len(query) > SEARCH_MAX_CHARS:
            return self._error(
                f"La búsqueda es demasiado larga (máximo {SEARCH_MAX_CHARS} caracteres).", 400
            )
        try:
            cities = self._provider.search_cities(query, SEARCH_LIMIT)
        except ConnectionError as exc:
            current_app.logger.warning("Búsqueda de ciudades fallida: %s", exc)
            return self._error(
                "No se puede buscar ahora: sin conexión con el servicio de ciudades. "
                "Inténtalo de nuevo en unos minutos.",
                503,
            )
        # El id solo existe en ciudades guardadas (favoritas), no en resultados de búsqueda.
        return jsonify([{k: v for k, v in asdict(c).items() if k != "id"} for c in cities])

    @staticmethod
    def _error(message: str, status: int):
        return jsonify(error=message), status
