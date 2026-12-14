"""Pruebas de integración de ``WeatherService`` (repositorio real, proveedor y reloj falsos).

Casos del plan: RF05-01 a RF05-06, RF06-01, RF06-03, RF06-04, RF09-06, RF09-07,
RF10-01 a RF10-05 y RF12-01 a RF12-04. Resultado esperado: RF-05, RF-06, RF-09,
RF-10 y RF-12 de docs/01-definicion.md, §5.3 (valores de ``source``) y las
interpretaciones A-1 y A-8 del plan.
"""

from datetime import timedelta

import pytest

from meteomonitor.models import AlertRule
from tests.fakes import make_city, make_history, make_reading

SEVILLA = {"name": "Sevilla", "latitude": 37.3891, "longitude": -5.9845}
TTL = 600  # segundos (CACHE_TTL_SECONDS por defecto)


def guardar_ciudad(repository, fake_clock, **datos):
    """Alta directa en el repositorio: la ciudad queda sin ninguna lectura."""
    ciudad, _ = repository.add_city(make_city(**datos), fake_clock.now())
    return ciudad


def guardar_lectura(repository, ciudad, observed_at, fetched_at, **valores):
    repository.save_readings(ciudad.id, [make_reading(observed_at, **valores)], fetched_at)


def panel(service):
    return service.get_dashboard()


def total_lecturas(repository, ciudad, fake_clock, dias=30):
    return len(repository.get_readings_since(ciudad.id, fake_clock.now() - timedelta(days=dias)))


# --- RF-05: caché por TTL -------------------------------------------------------------------------

def test_rf05_01_un_segundo_antes_del_ttl_se_sirve_la_cache_sin_llamar_a_la_api(service, fake_provider, fake_clock):
    """RF05-01: lectura de hace TTL − 1 s → ``source: cache`` y ninguna llamada nueva."""
    service.add_favorite(make_city())
    llamadas = fake_provider.weather_call_count
    fake_clock.advance(seconds=TTL - 1)

    [elemento] = panel(service)

    assert elemento["source"] == "cache"
    assert elemento["offline"] is False
    assert fake_provider.weather_call_count == llamadas


def test_rf05_02_con_el_ttl_exacto_ya_se_llama_a_la_api(service, fake_provider, fake_clock):
    """RF05-02: «menos de TTL» → caché; con exactamente el TTL ya no es menos y se llama a la API."""
    service.add_favorite(make_city())
    llamadas = fake_provider.weather_call_count
    fake_clock.advance(seconds=TTL)

    [elemento] = panel(service)

    assert elemento["source"] == "api"
    assert fake_provider.weather_call_count == llamadas + 1


def test_rf05_03_un_segundo_despues_del_ttl_se_llama_a_la_api(service, fake_provider, fake_clock):
    """RF05-03: TTL + 1 s → ``source: api``."""
    service.add_favorite(make_city())
    llamadas = fake_provider.weather_call_count
    fake_clock.advance(seconds=TTL + 1)

    [elemento] = panel(service)

    assert elemento["source"] == "api"
    assert fake_provider.weather_call_count == llamadas + 1


def test_rf05_04_dos_consultas_seguidas_hacen_como_mucho_una_llamada_por_ciudad(
    service, fake_provider, repository, fake_clock
):
    """RF05-04 / RNF-07: la segunda consulta del panel sale de la caché."""
    guardar_ciudad(repository, fake_clock)
    guardar_ciudad(repository, fake_clock, **SEVILLA)

    primera = panel(service)
    segunda = panel(service)

    assert [e["source"] for e in primera] == ["api", "api"]
    assert [e["source"] for e in segunda] == ["cache", "cache"]
    assert fake_provider.weather_call_count == 2


@pytest.mark.parametrize(
    "observada_hace, obtenida_hace, fuente",
    [(7200, 60, "cache"), (60, TTL + 100, "api")],
    ids=["observada-antigua-pero-obtenida-hace-poco", "observada-reciente-pero-obtenida-hace-mucho"],
)
def test_rf05_05_la_cache_se_mide_con_fetched_at_y_no_con_observed_at(
    service, fake_provider, repository, fake_clock, observada_hace, obtenida_hace, fuente
):
    """RF05-05 / §5.3: Open-Meteo redondea la observación, así que manda el momento en que se obtuvo."""
    ciudad = guardar_ciudad(repository, fake_clock)
    ahora = fake_clock.now()
    guardar_lectura(
        repository, ciudad, ahora - timedelta(seconds=observada_hace), ahora - timedelta(seconds=obtenida_hace)
    )

    [elemento] = panel(service)

    assert elemento["source"] == fuente
    assert fake_provider.weather_call_count == (0 if fuente == "cache" else 1)


@pytest.mark.parametrize(
    "segundos, fuente",
    [(0, "cache"), (59, "cache"), (60, "api"), (61, "api")],
)
def test_rf05_06_con_cache_ttl_seconds_60_el_limite_esta_en_60_segundos(
    make_service, fake_provider, repository, fake_clock, segundos, fuente
):
    """RF05-06: METEOMONITOR_CACHE_TTL_SECONDS=60 → 59 s caché, 60 s API."""
    servicio = make_service(cache_ttl_seconds=60)
    servicio.add_favorite(make_city())
    fake_clock.advance(seconds=segundos)

    [elemento] = panel(servicio)

    assert elemento["source"] == fuente


# --- RF-06: persistencia de lecturas -------------------------------------------------------------------

def test_rf06_01_al_anadir_una_favorita_se_cargan_sus_ultimas_24_horas(service, repository, fake_clock):
    """RF06-01: justo después de añadirla hay al menos 20 lecturas."""
    ciudad, creada = service.add_favorite(make_city())

    assert creada is True
    assert total_lecturas(repository, ciudad, fake_clock) >= 20


def test_rf06_01_anadir_una_ciudad_que_ya_existe_no_vuelve_a_llamar_a_la_api(service, fake_provider):
    """RF06-01 / RF-02: la alta repetida no duplica ni gasta una llamada."""
    service.add_favorite(make_city())

    _, creada = service.add_favorite(make_city())

    assert creada is False
    assert fake_provider.weather_call_count == 1


def test_rf06_03_la_lectura_obtenida_al_consultar_el_panel_queda_guardada(
    service, fake_provider, repository, fake_clock
):
    """RF06-03: cada lectura nueva de la API queda en ``readings``."""
    ciudad = guardar_ciudad(repository, fake_clock)
    ahora = fake_clock.now()
    fake_provider.set_weather(ciudad, make_reading(ahora, temperature=23.4), make_history(ahora))
    assert repository.get_latest_reading(ciudad.id) is None

    [elemento] = panel(service)

    guardada = repository.get_latest_reading(ciudad.id)
    assert elemento["source"] == "api"
    assert guardada.temperature == 23.4
    assert total_lecturas(repository, ciudad, fake_clock) >= 20


def test_rf06_04_si_el_proveedor_falla_al_anadir_la_ciudad_se_guarda_sin_lecturas(
    service, fake_provider, repository
):
    """RF06-04 / CU-01 4b: la favorita se guarda igualmente y el histórico se irá llenando."""
    fake_provider.fail()

    ciudad, creada = service.add_favorite(make_city())

    assert creada is True
    assert repository.list_cities() == [ciudad]
    assert repository.get_latest_reading(ciudad.id) is None


# --- RF-09: alertas en el panel -----------------------------------------------------------------------------

def test_rf09_06_cada_ciudad_recibe_las_reglas_globales_y_las_suyas_pero_no_las_de_otra(
    service, fake_provider, repository, fake_clock
):
    """RF09-06: lectura por defecto del proveedor falso: 20 °C, 50 %, 10 km/h."""
    a = guardar_ciudad(repository, fake_clock)
    b = guardar_ciudad(repository, fake_clock, **SEVILLA)
    global_ = service.add_alert_rule(AlertRule("temperature", ">", 10.0))
    regla_a = service.add_alert_rule(AlertRule("humidity", ">=", 50.0, city_id=a.id))
    regla_b = service.add_alert_rule(AlertRule("wind_speed", ">", 5.0, city_id=b.id))
    no_cumplida = service.add_alert_rule(AlertRule("temperature", ">", 30.0))

    elemento_a, elemento_b = panel(service)

    assert [r.id for r in elemento_a["triggered_rules"]] == [global_.id, regla_a.id]
    assert [r.id for r in elemento_b["triggered_rules"]] == [global_.id, regla_b.id]
    assert no_cumplida.id not in [r.id for r in elemento_a["triggered_rules"] + elemento_b["triggered_rules"]]


def test_rf09_07_una_ciudad_sin_lectura_no_tiene_alertas_y_no_da_error(
    service, fake_provider, repository, fake_clock
):
    """RF09-07: ``source: none`` con reglas → ``triggered_rules`` vacío."""
    guardar_ciudad(repository, fake_clock)
    service.add_alert_rule(AlertRule("temperature", ">", -50.0))
    fake_provider.fail()

    [elemento] = panel(service)

    assert elemento["source"] == "none"
    assert elemento["reading"] is None
    assert elemento["triggered_rules"] == []


# --- RF-10: resiliencia ---------------------------------------------------------------------------------------

def test_rf10_01_con_la_api_caida_y_la_lectura_caducada_se_devuelve_la_ultima_guardada(
    service, fake_provider, fake_clock
):
    """RF10-01: ``source: stored``, ``offline: true`` y la hora de la última lectura guardada."""
    service.add_favorite(make_city())
    hora_guardada = fake_clock.now()
    fake_provider.fail()
    fake_clock.advance(seconds=TTL + 1)

    [elemento] = panel(service)

    assert elemento["source"] == "stored"
    assert elemento["offline"] is True
    assert elemento["reading"].observed_at == hora_guardada


def test_rf10_02_con_la_api_caida_y_sin_datos_guardados_no_hay_lectura(
    service, fake_provider, repository, fake_clock
):
    """RF10-02: ``source: none``, ``offline: true`` y ``reading: None`` (sin error)."""
    guardar_ciudad(repository, fake_clock)
    fake_provider.fail()

    [elemento] = panel(service)

    assert elemento["source"] == "none"
    assert elemento["offline"] is True
    assert elemento["reading"] is None


def test_rf10_03_una_ciudad_con_datos_y_otra_sin_ellos_conviven_con_la_api_caida(
    service, fake_provider, repository, fake_clock
):
    """RF10-03: el panel devuelve las dos ciudades; ninguna provoca una excepción."""
    service.add_favorite(make_city())
    guardar_ciudad(repository, fake_clock, **SEVILLA)
    fake_provider.fail()
    fake_clock.advance(seconds=TTL + 1)

    con_datos, sin_datos = panel(service)

    assert (con_datos["source"], con_datos["offline"]) == ("stored", True)
    assert con_datos["reading"] is not None
    assert (sin_datos["source"], sin_datos["offline"]) == ("none", True)
    assert sin_datos["reading"] is None


def test_rf10_04_con_la_api_caida_pero_la_cache_vigente_no_hay_aviso_de_sin_conexion(
    service, fake_provider, fake_clock
):
    """RF10-04 / A-1: dentro del TTL no se llama a la API (RF-05, §5.3); se devuelve la caché sin aviso."""
    service.add_favorite(make_city())
    fake_provider.fail()
    llamadas = fake_provider.weather_call_count
    fake_clock.advance(seconds=TTL - 1)

    [elemento] = panel(service)

    assert elemento["source"] == "cache"
    assert elemento["offline"] is False
    assert fake_provider.weather_call_count == llamadas


def test_rf10_05_cuando_vuelve_la_api_el_aviso_desaparece_en_el_siguiente_refresco(
    service, fake_provider, fake_clock
):
    """RF10-05 / CU-06 paso 4: tras la caída, la siguiente consulta con la API activa vuelve a ``api``."""
    service.add_favorite(make_city())
    fake_provider.fail()
    fake_clock.advance(seconds=TTL + 1)
    assert panel(service)[0]["offline"] is True

    fake_provider.recover()
    [elemento] = panel(service)

    assert elemento["source"] == "api"
    assert elemento["offline"] is False
    assert elemento["reading"].observed_at == fake_clock.now()


# --- RF-12: retención --------------------------------------------------------------------------------------------

def sembrar_lectura_antigua(repository, ciudad, fake_clock, antiguedad: timedelta):
    """Una lectura con la antigüedad dada, 'obtenida ahora' para que la caché la dé por vigente."""
    ahora = fake_clock.now()
    guardar_lectura(repository, ciudad, ahora - antiguedad, ahora)


def test_rf12_01_una_lectura_de_exactamente_7_dias_se_conserva_al_consultar_el_panel(
    service, repository, fake_clock
):
    """RF12-01 / A-8: «más de 7 días» se borra; con exactamente 7 días no."""
    ciudad = guardar_ciudad(repository, fake_clock)
    sembrar_lectura_antigua(repository, ciudad, fake_clock, timedelta(days=7))

    panel(service)

    assert total_lecturas(repository, ciudad, fake_clock) == 1


def test_rf12_02_una_lectura_de_7_dias_y_1_segundo_se_borra_al_consultar_el_panel(
    service, repository, fake_clock
):
    """RF12-02: un segundo más de 7 días → desaparece tras consultar ``/api/dashboard``."""
    ciudad = guardar_ciudad(repository, fake_clock)
    sembrar_lectura_antigua(repository, ciudad, fake_clock, timedelta(days=7, seconds=1))

    panel(service)

    assert total_lecturas(repository, ciudad, fake_clock) == 0


def test_rf12_03_al_guardar_lecturas_se_purgan_las_antiguas_de_otras_ciudades(
    service, repository, fake_clock
):
    """RF12-03: «tras guardar lecturas» (aquí, al añadir una favorita) se borran las de más de 7 días."""
    vieja = guardar_ciudad(repository, fake_clock)
    sembrar_lectura_antigua(repository, vieja, fake_clock, timedelta(days=8))

    nueva, _ = service.add_favorite(make_city(**SEVILLA))

    assert total_lecturas(repository, vieja, fake_clock) == 0
    assert total_lecturas(repository, nueva, fake_clock) >= 20


@pytest.mark.parametrize(
    "antiguedad, se_conserva",
    [
        (timedelta(days=3), False),
        (timedelta(days=2, seconds=1), False),
        (timedelta(days=2), True),
        (timedelta(days=1), True),
    ],
    ids=["3-dias", "2-dias-y-1-s", "2-dias-exactos", "1-dia"],
)
def test_rf12_04_con_retention_days_2_solo_se_conservan_las_de_2_dias_o_menos(
    make_service, repository, fake_clock, antiguedad, se_conserva
):
    """RF12-04: METEOMONITOR_RETENTION_DAYS=2."""
    servicio = make_service(retention_days=2)
    ciudad = guardar_ciudad(repository, fake_clock)
    sembrar_lectura_antigua(repository, ciudad, fake_clock, antiguedad)

    panel(servicio)

    assert total_lecturas(repository, ciudad, fake_clock) == (1 if se_conserva else 0)
