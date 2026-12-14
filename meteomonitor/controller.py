"""Capa de presentación HTTP: rutas Flask de MeteoMonitor.

El controlador solo valida la entrada, traduce peticiones HTTP a llamadas de
``WeatherService`` y sus resultados a JSON/HTML. No contiene lógica de negocio
ni SQL.
"""

from __future__ import annotations

import math
import re
from dataclasses import asdict
from typing import Any

from flask import Blueprint, current_app, jsonify, render_template, request

from .config import Config
from .models import AlertRule, City, Reading
from .service import WeatherService

SEARCH_MIN_CHARS = 2
SEARCH_MAX_CHARS = 100
HISTORY_MIN_HOURS = 1
HISTORY_MAX_HOURS = 168  # 7 días, la retención por defecto
HISTORY_DEFAULT_HOURS = 24
TEXT_MAX_CHARS = 120
COORD_DECIMALS = 4  # ~11 m: dos puntos tan cercanos se consideran la misma ciudad
MAX_DB_ID = 2**63 - 1  # mayor INTEGER de SQLite: un id mayor no puede existir (y SQLite lo rechaza)
_TIMEZONE_RE = re.compile(r"^[A-Za-z0-9_+\-/]{1,64}$")


class DashboardController:
    """Expone la página única y la API JSON mediante un Blueprint de Flask."""

    def __init__(self, config: Config, service: WeatherService) -> None:
        self._config = config
        self._service = service
        self.blueprint = Blueprint("dashboard", __name__)
        self._register_routes()

    def _register_routes(self) -> None:
        bp = self.blueprint
        bp.add_url_rule("/", view_func=self.index, methods=["GET"])
        bp.add_url_rule("/health", view_func=self.health, methods=["GET"])
        bp.add_url_rule("/api/status", view_func=self.status, methods=["GET"])
        bp.add_url_rule("/api/cities/search", view_func=self.search, methods=["GET"])
        # Las ciudades guardadas (favoritas) viven en /api/cities.
        bp.add_url_rule("/api/cities", view_func=self.list_favorites, methods=["GET"])
        bp.add_url_rule("/api/cities", view_func=self.add_favorite, methods=["POST"])
        bp.add_url_rule(
            "/api/cities/<int:city_id>", view_func=self.delete_favorite, methods=["DELETE"]
        )
        bp.add_url_rule("/api/cities/<int:city_id>/history", view_func=self.history, methods=["GET"])
        bp.add_url_rule("/api/dashboard", view_func=self.dashboard, methods=["GET"])
        bp.add_url_rule("/api/alerts", view_func=self.list_alerts, methods=["GET"])
        bp.add_url_rule("/api/alerts", view_func=self.add_alert, methods=["POST"])
        bp.add_url_rule("/api/alerts/<int:rule_id>", view_func=self.delete_alert, methods=["DELETE"])

    # --- Página y estado -----------------------------------------------------

    def index(self):
        return render_template("index.html")

    def health(self):
        return jsonify(status="ok")

    def status(self):
        return jsonify(
            demo=self._config.demo,
            refresh_seconds=self._config.refresh_seconds,
        )

    # --- Búsqueda de ciudades ------------------------------------------------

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
            cities = self._service.search_cities(query)
        except ConnectionError as exc:
            current_app.logger.warning("Búsqueda de ciudades fallida: %s", exc)
            return self._error(
                "No se puede buscar ahora: sin conexión con el servicio de ciudades. "
                "Inténtalo de nuevo en unos minutos.",
                503,
            )
        # El id solo existe en ciudades guardadas (favoritas), no en resultados de búsqueda.
        return jsonify([{k: v for k, v in asdict(c).items() if k != "id"} for c in cities])

    # --- Favoritas -----------------------------------------------------------

    def list_favorites(self):
        return jsonify([asdict(city) for city in self._service.list_favorites()])

    def add_favorite(self):
        payload = request.get_json(force=True, silent=True)
        if not isinstance(payload, dict):
            return self._error(
                "El cuerpo debe ser un objeto JSON con los datos de la ciudad "
                "(name, country, admin1, latitude, longitude, timezone).",
                400,
            )
        try:
            city = self._parse_city(payload)
        except ValueError as exc:
            return self._error(str(exc), 400)
        saved, created = self._service.add_favorite(city)
        if not created:
            return self._error(f"{saved.display_name()} ya está en favoritas.", 409)
        return jsonify(asdict(saved)), 201

    def delete_favorite(self, city_id: int):
        if city_id > MAX_DB_ID or not self._service.remove_favorite(city_id):
            return self._error(f"No existe ninguna ciudad favorita con id {city_id}.", 404)
        return "", 204

    # --- Panel e histórico ---------------------------------------------------

    def dashboard(self):
        items = []
        for item in self._service.get_dashboard():
            reading = item["reading"]
            entry = {
                "city": asdict(item["city"]),
                "reading": self._reading_json(reading) if reading else None,
                "source": item["source"],
                "offline": item["offline"],
                "triggered_alerts": [
                    {"id": rule.id, "text": rule.describe()} for rule in item["triggered_rules"]
                ],
            }
            if reading is None:
                entry["error"] = "Sin datos disponibles para esta ciudad."
            items.append(entry)
        return jsonify(items)

    def history(self, city_id: int):
        raw = request.args.get("hours", str(HISTORY_DEFAULT_HOURS))
        try:
            hours = int(raw)
        except ValueError:
            hours = 0
        if not HISTORY_MIN_HOURS <= hours <= HISTORY_MAX_HOURS:
            return self._error(
                f"El parámetro «hours» debe ser un entero entre {HISTORY_MIN_HOURS} y {HISTORY_MAX_HOURS}.",
                400,
            )
        readings = self._service.get_history(city_id, hours) if city_id <= MAX_DB_ID else None
        if readings is None:
            return self._error(f"No existe ninguna ciudad favorita con id {city_id}.", 404)
        return jsonify([self._reading_json(r) for r in readings])

    # --- Reglas de alerta ----------------------------------------------------

    def list_alerts(self):
        return jsonify([self._rule_json(r) for r in self._service.list_alert_rules()])

    def add_alert(self):
        payload = request.get_json(force=True, silent=True)
        if not isinstance(payload, dict):
            return self._error(
                "El cuerpo debe ser un objeto JSON con la regla (metric, operator, threshold y, "
                "opcionalmente, city_id).",
                400,
            )
        try:
            rule = self._service.add_alert_rule(self._parse_rule(payload))
        except ValueError as exc:
            return self._error(str(exc), 400)
        return jsonify(self._rule_json(rule)), 201

    def delete_alert(self, rule_id: int):
        if rule_id > MAX_DB_ID or not self._service.remove_alert_rule(rule_id):
            return self._error(f"No existe ninguna regla de alerta con id {rule_id}.", 404)
        return "", 204

    # --- Auxiliares ----------------------------------------------------------

    @staticmethod
    def _error(message: str, status: int):
        return jsonify(error=message), status

    @staticmethod
    def _reading_json(reading: Reading) -> dict[str, Any]:
        """Lectura en JSON; el instante va en tiempo Unix (UTC), la hora local la calcula el navegador."""
        return {
            "observed_at": int(reading.observed_at.timestamp()),
            "temperature": reading.temperature,
            "apparent_temperature": reading.apparent_temperature,
            "humidity": reading.humidity,
            "wind_speed": reading.wind_speed,
            "weather_code": reading.weather_code,
            "weather_text": reading.weather_text(),
        }

    @staticmethod
    def _rule_json(rule: AlertRule) -> dict[str, Any]:
        return {**asdict(rule), "text": rule.describe()}

    @staticmethod
    def _parse_rule(payload: dict[str, Any]) -> AlertRule:
        """Valida el cuerpo de una regla y lo convierte en ``AlertRule`` (o ``ValueError``)."""
        for key in ("metric", "operator"):
            if not isinstance(payload.get(key), str):
                raise ValueError(f"Falta el campo «{key}» o no es texto.")
        threshold = payload.get("threshold")
        if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not math.isfinite(threshold):
            raise ValueError("El campo «threshold» es obligatorio y debe ser un número.")
        city_id = payload.get("city_id")
        if city_id is not None and (isinstance(city_id, bool) or not isinstance(city_id, int)):
            raise ValueError("El campo «city_id» debe ser un entero (o null para una regla global).")
        if city_id is not None and abs(city_id) > MAX_DB_ID:
            raise ValueError(f"No existe ninguna ciudad con id {city_id}.")
        return AlertRule(
            metric=payload["metric"],
            operator=payload["operator"],
            threshold=float(threshold),
            city_id=city_id,
        )

    @classmethod
    def _parse_city(cls, payload: dict[str, Any]) -> City:
        """Valida el cuerpo de una petición y lo convierte en ``City`` (o ``ValueError``)."""
        return City(
            name=cls._text(payload, "name", required=True),
            country=cls._text(payload, "country", required=False) or "",
            admin1=cls._text(payload, "admin1", required=False),
            latitude=cls._coordinate(payload, "latitude", 90),
            longitude=cls._coordinate(payload, "longitude", 180),
            timezone=cls._timezone(payload),
        )

    @staticmethod
    def _text(payload: dict[str, Any], key: str, required: bool) -> str | None:
        value = payload.get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            if required:
                raise ValueError(f"Falta el campo «{key}».")
            return None
        if not isinstance(value, str):
            raise ValueError(f"El campo «{key}» debe ser texto.")
        value = value.strip()
        if len(value) > TEXT_MAX_CHARS:
            raise ValueError(f"El campo «{key}» es demasiado largo (máximo {TEXT_MAX_CHARS} caracteres).")
        return value

    @staticmethod
    def _coordinate(payload: dict[str, Any], key: str, limit: int) -> float:
        value = payload.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"El campo «{key}» es obligatorio y debe ser un número.")
        if not -limit <= value <= limit:  # también rechaza NaN e infinitos
            raise ValueError(f"El campo «{key}» debe estar entre -{limit} y {limit}.")
        return round(float(value), COORD_DECIMALS)

    @staticmethod
    def _timezone(payload: dict[str, Any]) -> str:
        value = payload.get("timezone")
        if not isinstance(value, str) or not _TIMEZONE_RE.match(value.strip()):
            raise ValueError("El campo «timezone» es obligatorio (p. ej. Europe/Madrid).")
        return value.strip()
