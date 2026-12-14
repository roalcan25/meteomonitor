"""Capa de presentación HTTP: rutas Flask de MeteoMonitor.

El controlador solo traduce peticiones HTTP a llamadas de la capa de servicio
y sus resultados a JSON/HTML. No contiene lógica de negocio ni SQL.
"""

from __future__ import annotations

from flask import Blueprint, jsonify, render_template

from .config import Config


class DashboardController:
    """Expone la página única y la API JSON mediante un Blueprint de Flask."""

    def __init__(self, config: Config) -> None:
        self._config = config
        self.blueprint = Blueprint("dashboard", __name__)
        self._register_routes()

    def _register_routes(self) -> None:
        bp = self.blueprint
        bp.add_url_rule("/", view_func=self.index, methods=["GET"])
        bp.add_url_rule("/health", view_func=self.health, methods=["GET"])
        bp.add_url_rule("/api/status", view_func=self.status, methods=["GET"])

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
