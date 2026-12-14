"""Modelos de datos de MeteoMonitor (dataclasses simples, sin dependencias)."""

from __future__ import annotations

import operator
from dataclasses import dataclass
from datetime import datetime

# Códigos meteorológicos WMO (los que devuelve Open-Meteo) → texto en español.
WMO_TEXTS: dict[int, str] = {
    0: "Despejado",
    1: "Mayormente despejado",
    2: "Parcialmente nublado",
    3: "Nublado",
    45: "Niebla",
    48: "Niebla con escarcha",
    51: "Llovizna ligera",
    53: "Llovizna moderada",
    55: "Llovizna intensa",
    56: "Llovizna helada ligera",
    57: "Llovizna helada intensa",
    61: "Lluvia ligera",
    63: "Lluvia moderada",
    65: "Lluvia intensa",
    66: "Lluvia helada ligera",
    67: "Lluvia helada intensa",
    71: "Nevada ligera",
    73: "Nevada moderada",
    75: "Nevada intensa",
    77: "Granizo fino",
    80: "Chubascos ligeros",
    81: "Chubascos moderados",
    82: "Chubascos violentos",
    85: "Chubascos de nieve ligeros",
    86: "Chubascos de nieve intensos",
    95: "Tormenta",
    96: "Tormenta con granizo ligero",
    99: "Tormenta con granizo fuerte",
}

# Métricas de una lectura que pueden usarse en reglas de alerta: nombre → (etiqueta, unidad).
METRICS: dict[str, tuple[str, str]] = {
    "temperature": ("Temperatura", "°C"),
    "apparent_temperature": ("Sensación térmica", "°C"),
    "humidity": ("Humedad", "%"),
    "wind_speed": ("Viento", "km/h"),
}

# Operadores de comparación permitidos en las reglas de alerta.
OPERATORS = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
}


@dataclass
class City:
    """Una ciudad (resultado de geocoding o favorita guardada)."""

    name: str
    country: str
    latitude: float
    longitude: float
    timezone: str
    admin1: str | None = None
    id: int | None = None

    def display_name(self) -> str:
        """Nombre completo legible, p. ej. 'Madrid, Comunidad de Madrid, España'."""
        parts = [self.name, self.admin1, self.country]
        return ", ".join(p for p in parts if p)


@dataclass
class Reading:
    """Una lectura meteorológica en un instante.

    ``observed_at`` es un datetime con zona horaria UTC. ``source`` indica si
    viene de la lectura actual (``current``) o del histórico por horas (``hourly``).
    ``fetched_at`` es el momento en que se obtuvo de la API (solo en lecturas
    guardadas); sirve para saber si la caché sigue vigente.
    """

    observed_at: datetime
    temperature: float
    apparent_temperature: float
    humidity: float
    wind_speed: float
    weather_code: int
    source: str = "current"
    city_id: int | None = None
    fetched_at: datetime | None = None

    def value_of(self, metric: str) -> float:
        """Valor de una métrica por nombre (para evaluar alertas)."""
        if metric not in METRICS:
            raise ValueError(f"Métrica no válida: {metric!r}")
        return getattr(self, metric)

    def weather_text(self) -> str:
        """Estado del cielo en español a partir del código WMO."""
        return WMO_TEXTS.get(self.weather_code, "Condición desconocida")


@dataclass
class AlertRule:
    """Regla de alerta por umbral, p. ej. «temperatura > 30 °C».

    Sin ``city_id`` es global (se aplica a todas las ciudades); con ``city_id``
    solo se aplica a esa ciudad. Lanza ``ValueError`` (en español) si la métrica
    o el operador no son válidos.
    """

    metric: str
    operator: str
    threshold: float
    city_id: int | None = None
    id: int | None = None

    def __post_init__(self) -> None:
        if self.metric not in METRICS:
            raise ValueError(
                f"La métrica {self.metric!r} no es válida. Valores permitidos: {', '.join(METRICS)}."
            )
        if self.operator not in OPERATORS:
            raise ValueError(
                f"El operador {self.operator!r} no es válido. Valores permitidos: {', '.join(OPERATORS)}."
            )

    def applies_to(self, city_id: int) -> bool:
        """``True`` si la regla es global o es de esta ciudad."""
        return self.city_id is None or self.city_id == city_id

    def is_triggered(self, reading: Reading) -> bool:
        """``True`` si la lectura cumple la condición de la regla (la alerta salta)."""
        return OPERATORS[self.operator](reading.value_of(self.metric), self.threshold)

    def describe(self) -> str:
        """Texto legible, p. ej. 'Temperatura > 30 °C'."""
        label, unit = METRICS[self.metric]
        return f"{label} {self.operator} {self.threshold:g} {unit}"
