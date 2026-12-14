"""Pruebas de integración de ``ReadingRepository`` con SQLite temporal.

Casos del plan: RF02-07, RF03-02, RF03-03, RF06-02, RF07 (orden del histórico),
RF10-01 (última lectura guardada), RF12-01/02 (purga), RF08-01/03 (reglas),
RNF04-01 y RNF11-01. Resultado esperado: RF-02, RF-03, RF-06, RF-07, RF-12,
RNF-04 y RNF-11 de docs/01-definicion.md y el esquema de §7.
"""

import sqlite3
from contextlib import closing
from datetime import timedelta

import pytest

from meteomonitor.models import AlertRule
from meteomonitor.repository import ReadingRepository
from tests.fakes import START, make_city, make_reading

T0 = START
SEVILLA = {"name": "Sevilla", "latitude": 37.3891, "longitude": -5.9845}


def tablas(db_path) -> set[str]:
    with closing(sqlite3.connect(db_path)) as conexion:
        filas = conexion.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {fila[0] for fila in filas}


def contar(db_path, tabla: str) -> int:
    with closing(sqlite3.connect(db_path)) as conexion:
        return conexion.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0]


# --- RNF-04: la BD se crea sola ------------------------------------------------------------

def test_rnf04_01_init_schema_crea_el_directorio_y_las_tres_tablas(tmp_path):
    """RNF04-01: crea el directorio de la BD y las tablas cities, readings y alert_rules."""
    base = tmp_path / "no" / "existe" / "meteo.db"
    repo = ReadingRepository(base)
    assert not base.parent.exists()

    repo.init_schema()

    assert base.exists()
    assert {"cities", "readings", "alert_rules"} <= tablas(base)


def test_rnf04_01_init_schema_se_puede_repetir_sin_perder_datos(tmp_path):
    """RNF04-01: «CREATE TABLE IF NOT EXISTS»: una segunda llamada no falla ni borra lo guardado."""
    repo = ReadingRepository(tmp_path / "meteo.db")
    repo.init_schema()
    repo.add_city(make_city(), T0)

    repo.init_schema()

    assert len(repo.list_cities()) == 1


# --- RF-02 / RF-03: favoritas -----------------------------------------------------------------

def test_rf02_07_anadir_dos_veces_las_mismas_coordenadas_devuelve_la_existente(repository):
    """RF02-07: la segunda alta no duplica y avisa con ``creada = False``."""
    primera, creada = repository.add_city(make_city(), T0)

    segunda, creada_otra_vez = repository.add_city(make_city(name="Otro nombre"), T0)

    assert creada is True and creada_otra_vez is False
    assert segunda.id == primera.id
    assert repository.list_cities() == [primera]


@pytest.mark.parametrize(
    "cambios",
    [{"latitude": 39.4700}, {"longitude": -0.3764}, {"latitude": -39.4699}],
    ids=["otra-latitud", "otra-longitud", "latitud-opuesta"],
)
def test_rf02_07_coordenadas_distintas_son_otra_ciudad(repository, cambios):
    """RF02-07: «mismas coordenadas» = latitud y longitud iguales; si alguna cambia, es otra ciudad."""
    repository.add_city(make_city(), T0)

    _, creada = repository.add_city(make_city(**cambios), T0)

    assert creada is True
    assert len(repository.list_cities()) == 2


def test_rf02_las_favoritas_siguen_ahi_con_otro_repositorio_sobre_la_misma_bd(repository, test_config):
    """RF-02 (criterio de la iteración 3): tras reiniciar, las favoritas persisten."""
    guardada, _ = repository.add_city(make_city(), T0)

    reabierto = ReadingRepository(test_config.active_db_path)

    assert reabierto.list_cities() == [guardada]


def test_rf03_02_borrar_una_ciudad_borra_sus_lecturas_y_sus_reglas_pero_no_lo_demas(repository):
    """RF03-02: cascada de lecturas y reglas de la ciudad; quedan las de otra ciudad y las globales."""
    valencia, _ = repository.add_city(make_city(), T0)
    sevilla, _ = repository.add_city(make_city(**SEVILLA), T0)
    for ciudad in (valencia, sevilla):
        repository.save_readings(
            ciudad.id,
            [make_reading(T0), make_reading(T0 - timedelta(hours=1), source="hourly")],
            T0,
        )
    repository.add_rule(AlertRule("temperature", ">", 30.0, city_id=valencia.id), T0)
    repository.add_rule(AlertRule("humidity", "<", 20.0, city_id=sevilla.id), T0)
    repository.add_rule(AlertRule("wind_speed", ">", 50.0), T0)

    assert repository.delete_city(valencia.id) is True

    assert repository.get_city(valencia.id) is None
    assert repository.get_readings_since(valencia.id, T0 - timedelta(days=1)) == []
    assert len(repository.get_readings_since(sevilla.id, T0 - timedelta(days=1))) == 2
    assert [regla.city_id for regla in repository.list_rules()] == [sevilla.id, None]
    assert contar(repository._db_path, "readings") == 2


def test_rf03_03_borrar_una_ciudad_que_no_existe_devuelve_false(repository):
    """RF03-03: id inexistente (y repetir el borrado) → ``False``, que el controlador traduce en 404."""
    ciudad, _ = repository.add_city(make_city(), T0)

    assert repository.delete_city(ciudad.id) is True
    assert repository.delete_city(ciudad.id) is False
    assert repository.delete_city(99999) is False


# --- RF-06 / RF-07: lecturas ------------------------------------------------------------------

def test_rf06_02_guardar_dos_veces_la_misma_lectura_no_la_duplica_y_actualiza_fetched_at(repository):
    """RF06-02: una sola fila por (ciudad, instante); la caché usa el ``fetched_at`` más reciente (§7)."""
    ciudad, _ = repository.add_city(make_city(), T0)
    lectura = make_reading(T0)

    repository.save_readings(ciudad.id, [lectura], T0)
    repository.save_readings(ciudad.id, [lectura], T0 + timedelta(minutes=10))

    guardadas = repository.get_readings_since(ciudad.id, T0 - timedelta(hours=1))
    assert len(guardadas) == 1
    assert guardadas[0].fetched_at == T0 + timedelta(minutes=10)


def test_rf06_01_se_guardan_todas_las_lecturas_enviadas(repository):
    """RF06-01: la lectura actual y las 24 horarias quedan en ``readings``."""
    ciudad, _ = repository.add_city(make_city(), T0)
    lecturas = [make_reading(T0)] + [
        make_reading(T0 - timedelta(hours=h), source="hourly") for h in range(1, 25)
    ]

    repository.save_readings(ciudad.id, lecturas, T0)

    assert contar(repository._db_path, "readings") == 25
    assert len(repository.get_readings_since(ciudad.id, T0 - timedelta(days=2))) >= 20


def test_rf07_01_el_historico_sale_ordenado_por_hora_y_solo_de_esa_ciudad(repository):
    """RF07-01: lecturas de la ciudad ordenadas de más antigua a más reciente, aunque se guardaran desordenadas."""
    valencia, _ = repository.add_city(make_city(), T0)
    sevilla, _ = repository.add_city(make_city(**SEVILLA), T0)
    horas = [5, 1, 9, 3, 7]  # desordenadas a propósito
    repository.save_readings(
        valencia.id,
        [make_reading(T0 - timedelta(hours=h, minutes=30), temperature=float(h)) for h in horas],
        T0,
    )
    repository.save_readings(sevilla.id, [make_reading(T0 - timedelta(hours=2))], T0)

    lecturas = repository.get_readings_since(valencia.id, T0 - timedelta(hours=8))

    assert [lectura.temperature for lectura in lecturas] == [7.0, 5.0, 3.0, 1.0]  # 9 h queda fuera
    assert [lectura.city_id for lectura in lecturas] == [valencia.id] * 4


def test_rf07_05_una_ciudad_sin_lecturas_da_una_lista_vacia(repository):
    """RF07-05: sin lecturas → lista vacía (la API responde 200 con ``[]``)."""
    ciudad, _ = repository.add_city(make_city(), T0)

    assert repository.get_readings_since(ciudad.id, T0 - timedelta(days=1)) == []


def test_rf10_01_la_ultima_lectura_es_la_de_instante_mas_reciente_sin_importar_el_orden_de_guardado(repository):
    """RF10-01: «últimos datos guardados» = la lectura con el ``observed_at`` más reciente."""
    ciudad, _ = repository.add_city(make_city(), T0)
    repository.save_readings(ciudad.id, [make_reading(T0, temperature=22.0)], T0)
    repository.save_readings(ciudad.id, [make_reading(T0 - timedelta(hours=3), temperature=15.0)], T0)

    assert repository.get_latest_reading(ciudad.id).temperature == 22.0


def test_rf10_02_sin_lecturas_no_hay_ultima_lectura(repository):
    """RF10-02: ciudad sin lecturas guardadas → ``None`` (el panel mostrará «Sin datos disponibles»)."""
    ciudad, _ = repository.add_city(make_city(), T0)

    assert repository.get_latest_reading(ciudad.id) is None


# --- RF-12: retención --------------------------------------------------------------------------

def test_rf12_01_una_lectura_de_exactamente_la_retencion_se_conserva(repository):
    """RF12-01 / A-8: «más de 7 días» → con exactamente 7 días no se borra."""
    ciudad, _ = repository.add_city(make_city(), T0)
    limite = T0 - timedelta(days=7)
    repository.save_readings(ciudad.id, [make_reading(limite)], T0)

    borradas = repository.purge_readings_before(limite)

    assert borradas == 0
    assert len(repository.get_readings_since(ciudad.id, T0 - timedelta(days=30))) == 1


def test_rf12_02_una_lectura_de_7_dias_y_1_segundo_se_borra(repository):
    """RF12-02: un segundo más de 7 días → se borra."""
    ciudad, _ = repository.add_city(make_city(), T0)
    limite = T0 - timedelta(days=7)
    repository.save_readings(ciudad.id, [make_reading(limite - timedelta(seconds=1))], T0)

    borradas = repository.purge_readings_before(limite)

    assert borradas == 1
    assert repository.get_latest_reading(ciudad.id) is None


def test_rf12_03_la_purga_afecta_a_todas_las_ciudades_y_cuenta_lo_borrado(repository):
    """RF12-03: se borran las lecturas antiguas de cualquier ciudad y se conservan las recientes."""
    valencia, _ = repository.add_city(make_city(), T0)
    sevilla, _ = repository.add_city(make_city(**SEVILLA), T0)
    for ciudad in (valencia, sevilla):
        repository.save_readings(
            ciudad.id,
            [make_reading(T0 - timedelta(days=10)), make_reading(T0 - timedelta(days=8)), make_reading(T0)],
            T0,
        )

    borradas = repository.purge_readings_before(T0 - timedelta(days=7))

    assert borradas == 4
    assert contar(repository._db_path, "readings") == 2


# --- RF-08: reglas ---------------------------------------------------------------------------------

def test_rf08_01_las_reglas_se_guardan_con_id_y_se_listan_en_orden(repository):
    """RF08-01: crear (global y de una ciudad) y listar reglas conserva todos sus campos."""
    ciudad, _ = repository.add_city(make_city(), T0)

    global_ = repository.add_rule(AlertRule("temperature", ">", 30.0), T0)
    de_ciudad = repository.add_rule(AlertRule("wind_speed", "<=", 12.5, city_id=ciudad.id), T0)

    assert global_.id is not None and de_ciudad.id is not None and global_.id != de_ciudad.id
    assert repository.list_rules() == [global_, de_ciudad]
    assert (de_ciudad.metric, de_ciudad.operator, de_ciudad.threshold, de_ciudad.city_id) == (
        "wind_speed", "<=", 12.5, ciudad.id,
    )


def test_rf08_03_borrar_una_regla_existente_y_una_inexistente(repository):
    """RF08-03: borrar una regla existente → ``True``; una inexistente → ``False`` (404 en la API)."""
    regla = repository.add_rule(AlertRule("humidity", ">=", 90.0), T0)

    assert repository.delete_rule(regla.id) is True
    assert repository.delete_rule(regla.id) is False
    assert repository.list_rules() == []


# --- RNF-11: SQL parametrizado -----------------------------------------------------------------------

def test_rnf11_01_un_nombre_con_codigo_sql_se_guarda_literal_y_las_tablas_siguen(repository):
    """RNF11-01: las consultas son parametrizadas; ``x'); DROP TABLE cities;--`` es solo un texto."""
    malicioso = "x'); DROP TABLE cities;--"
    ciudad, creada = repository.add_city(
        make_city(name=malicioso, admin1=malicioso, country=malicioso), T0
    )

    assert creada is True
    assert repository.get_city(ciudad.id).name == malicioso
    assert {"cities", "readings", "alert_rules"} <= tablas(repository._db_path)
    assert [c.name for c in repository.list_cities()] == [malicioso]
