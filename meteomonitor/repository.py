"""Persistencia en SQLite: ciudades favoritas y lecturas.

Es el único módulo que conoce SQL. Abre una conexión por operación (segura con
varios hilos), activa las claves foráneas en cada una y usa siempre consultas
parametrizadas. Los instantes se guardan como tiempo Unix en UTC (INTEGER).
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

from .models import City, Reading

SCHEMA = """
CREATE TABLE IF NOT EXISTS cities (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT    NOT NULL,
    admin1     TEXT,
    country    TEXT    NOT NULL,
    latitude   REAL    NOT NULL,
    longitude  REAL    NOT NULL,
    timezone   TEXT    NOT NULL,
    created_at INTEGER NOT NULL,
    UNIQUE (latitude, longitude)
);

CREATE TABLE IF NOT EXISTS readings (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    city_id              INTEGER NOT NULL REFERENCES cities(id) ON DELETE CASCADE,
    observed_at          INTEGER NOT NULL,
    temperature          REAL,
    apparent_temperature REAL,
    humidity             REAL,
    wind_speed           REAL,
    weather_code         INTEGER,
    source               TEXT    NOT NULL CHECK (source IN ('current', 'hourly')),
    fetched_at           INTEGER NOT NULL,
    UNIQUE (city_id, observed_at)
);

CREATE TABLE IF NOT EXISTS alert_rules (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    city_id    INTEGER REFERENCES cities(id) ON DELETE CASCADE,
    metric     TEXT    NOT NULL CHECK (metric IN
               ('temperature', 'apparent_temperature', 'humidity', 'wind_speed')),
    operator   TEXT    NOT NULL CHECK (operator IN ('>', '>=', '<', '<=')),
    threshold  REAL    NOT NULL,
    created_at INTEGER NOT NULL
);
"""


class ReadingRepository:
    """Acceso a la base de datos SQLite de MeteoMonitor.

    Iteración 3: ciudades y guardado de lecturas. Las consultas de lecturas y
    las reglas de alerta se añaden en la iteración 4 (la tabla ``alert_rules``
    ya se crea ahora).
    """

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Conexión con claves foráneas activas; confirma o revierte y cierra."""
        conn = sqlite3.connect(self._db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            with conn:  # commit si todo va bien, rollback si hay excepción
                yield conn
        finally:
            conn.close()

    def init_schema(self) -> None:
        """Crea el directorio y las tablas si no existen (idempotente)."""
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(SCHEMA)

    # --- Ciudades ----------------------------------------------------------

    def add_city(self, city: City, created_at: datetime) -> tuple[City, bool]:
        """Inserta una ciudad. Devuelve ``(ciudad_con_id, creada)``.

        Si ya existía una con las mismas coordenadas (restricción UNIQUE) no
        inserta nada y devuelve la existente con ``creada = False``.
        """
        try:
            with self._connect() as conn:
                cursor = conn.execute(
                    "INSERT INTO cities (name, admin1, country, latitude, longitude, timezone, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        city.name,
                        city.admin1,
                        city.country,
                        city.latitude,
                        city.longitude,
                        city.timezone,
                        int(created_at.timestamp()),
                    ),
                )
                new_id = cursor.lastrowid
        except sqlite3.IntegrityError:
            existing = self.find_city_by_coords(city.latitude, city.longitude)
            if existing is None:  # no era un duplicado de coordenadas
                raise
            return existing, False
        return City(
            id=new_id,
            name=city.name,
            admin1=city.admin1,
            country=city.country,
            latitude=city.latitude,
            longitude=city.longitude,
            timezone=city.timezone,
        ), True

    def get_city(self, city_id: int) -> City | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM cities WHERE id = ?", (city_id,)).fetchone()
        return self._to_city(row) if row else None

    def find_city_by_coords(self, latitude: float, longitude: float) -> City | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM cities WHERE latitude = ? AND longitude = ?",
                (latitude, longitude),
            ).fetchone()
        return self._to_city(row) if row else None

    def list_cities(self) -> list[City]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM cities ORDER BY id").fetchall()
        return [self._to_city(row) for row in rows]

    def delete_city(self, city_id: int) -> bool:
        """Borra la ciudad (y, en cascada, sus lecturas y reglas). ``False`` si no existe."""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM cities WHERE id = ?", (city_id,))
        return cursor.rowcount > 0

    # --- Lecturas ----------------------------------------------------------

    def save_readings(self, city_id: int, readings: list[Reading], fetched_at: datetime) -> int:
        """Guarda lecturas ignorando las ya existentes (mismo instante). Devuelve las nuevas."""
        rows = [
            (
                city_id,
                int(r.observed_at.timestamp()),
                r.temperature,
                r.apparent_temperature,
                r.humidity,
                r.wind_speed,
                r.weather_code,
                r.source,
                int(fetched_at.timestamp()),
            )
            for r in readings
        ]
        with self._connect() as conn:
            cursor = conn.executemany(
                "INSERT OR IGNORE INTO readings (city_id, observed_at, temperature, "
                "apparent_temperature, humidity, wind_speed, weather_code, source, fetched_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )
        return cursor.rowcount

    # --- Auxiliares ----------------------------------------------------------

    @staticmethod
    def _to_city(row: sqlite3.Row) -> City:
        return City(
            id=row["id"],
            name=row["name"],
            admin1=row["admin1"],
            country=row["country"],
            latitude=row["latitude"],
            longitude=row["longitude"],
            timezone=row["timezone"],
        )
