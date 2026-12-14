"""Pruebas unitarias de los modelos (``Reading`` y ``AlertRule``).

Casos del plan (docs/02-plan-pruebas.md §6): RF04-02, RF08-01, RF08-02 (nivel de
modelo) y RF09-01 a RF09-05. Los resultados esperados salen de los criterios de
aceptación de RF-04, RF-08 y RF-09 y de las interpretaciones del §5 del plan.
"""

import pytest

from meteomonitor.models import AlertRule
from tests.fakes import make_reading

METRICAS = ["temperature", "apparent_temperature", "humidity", "wind_speed"]
OPERADORES = [">", ">=", "<", "<="]

# Códigos del estándar WMO que devuelve Open-Meteo (weather_code).
CODIGOS_WMO = [
    0, 1, 2, 3, 45, 48, 51, 53, 55, 56, 57, 61, 63, 65, 66, 67,
    71, 73, 75, 77, 80, 81, 82, 85, 86, 95, 96, 99,
]
CODIGO_NO_WMO = 4


# --- RF-04: estado del cielo en español a partir del código WMO ----------------

@pytest.mark.parametrize(
    "codigo, texto",
    [(0, "Despejado"), (61, "Lluvia ligera"), (95, "Tormenta")],
)
def test_rf04_02_traduce_el_codigo_wmo_a_texto_en_espanol(codigo, texto):
    """RF04-02: 0 → «Despejado», 61 → «Lluvia ligera», 95 → «Tormenta»."""
    assert make_reading(weather_code=codigo).weather_text() == texto


@pytest.mark.parametrize("codigo", [CODIGO_NO_WMO, 100, -1])
def test_rf04_02_codigo_desconocido_da_un_texto_no_vacio(codigo):
    """RF04-02 / A-6: un código desconocido no rompe nada y da un texto no vacío."""
    texto = make_reading(weather_code=codigo).weather_text()

    assert isinstance(texto, str)
    assert texto.strip()


@pytest.mark.parametrize("codigo", CODIGOS_WMO)
def test_rf04_02_todos_los_codigos_wmo_estan_traducidos(codigo):
    """RF04-02: ningún código oficial cae en el texto de «código desconocido»."""
    texto = make_reading(weather_code=codigo).weather_text()
    texto_desconocido = make_reading(weather_code=CODIGO_NO_WMO).weather_text()

    assert texto.strip()
    assert texto != texto_desconocido


# --- RF-08: crear reglas válidas y rechazar las no válidas -----------------------

@pytest.mark.parametrize("ciudad", [None, 7], ids=["global", "de-una-ciudad"])
@pytest.mark.parametrize("operador", OPERADORES)
@pytest.mark.parametrize("metrica", METRICAS)
def test_rf08_01_acepta_las_4_metricas_y_los_4_operadores(metrica, operador, ciudad):
    """RF08-01: regla global o de una ciudad con cualquier métrica y operador permitidos."""
    regla = AlertRule(metric=metrica, operator=operador, threshold=30.0, city_id=ciudad)

    assert (regla.metric, regla.operator, regla.threshold, regla.city_id) == (
        metrica, operador, 30.0, ciudad,
    )


@pytest.mark.parametrize(
    "metrica", ["pressure", "", "Temperature", "temperatura", None, 5],
)
def test_rf08_02_rechaza_una_metrica_no_permitida(metrica):
    """RF08-02: métrica fuera de la lista (temperature, apparent_temperature, humidity, wind_speed)."""
    with pytest.raises(ValueError) as error:
        AlertRule(metric=metrica, operator=">", threshold=30.0)

    assert str(error.value).strip()


@pytest.mark.parametrize("operador", ["==", "!=", "=>", "=<", "<>", "", "gt", None])
def test_rf08_02_rechaza_un_operador_no_permitido(operador):
    """RF08-02: operador fuera de la lista (>, >=, <, <=)."""
    with pytest.raises(ValueError) as error:
        AlertRule(metric="temperature", operator=operador, threshold=30.0)

    assert str(error.value).strip()


# --- RF-09: cuándo salta una alerta --------------------------------------------------

@pytest.mark.parametrize("metrica", METRICAS)
@pytest.mark.parametrize(
    "operador, salta",
    [(">", False), (">=", True), ("<", False), ("<=", True)],
)
def test_rf09_01_valor_igual_al_umbral(metrica, operador, salta):
    """RF09-01 (caso límite): con el valor igual al umbral, solo saltan >= y <=."""
    lectura = make_reading(**{metrica: 30.0})
    regla = AlertRule(metric=metrica, operator=operador, threshold=30.0)

    assert regla.is_triggered(lectura) is salta


@pytest.mark.parametrize(
    "operador, valor, umbral, salta",
    [
        (">", 31.0, 30.0, True), (">", 30.1, 30.0, True),
        (">", 29.9, 30.0, False), (">", 29.0, 30.0, False),
        (">=", 31.0, 30.0, True), (">=", 30.1, 30.0, True),
        (">=", 29.9, 30.0, False), (">=", 29.0, 30.0, False),
        ("<", 29.0, 30.0, True), ("<", 29.9, 30.0, True),
        ("<", 30.1, 30.0, False), ("<", 31.0, 30.0, False),
        ("<=", 29.0, 30.0, True), ("<=", 29.9, 30.0, True),
        ("<=", 30.1, 30.0, False), ("<=", 31.0, 30.0, False),
        (">", -5.0, -10.0, True), ("<", -15.0, -10.0, True), ("<", -5.0, -10.0, False),
    ],
)
def test_rf09_02_salta_solo_cuando_se_cumple_la_comparacion(operador, valor, umbral, salta):
    """RF09-02: por encima y por debajo del umbral (incluidos 0,1 de diferencia y negativos)."""
    regla = AlertRule(metric="temperature", operator=operador, threshold=umbral)

    assert regla.is_triggered(make_reading(temperature=valor)) is salta


@pytest.mark.parametrize(
    "metrica, valor",
    [("temperature", 10.0), ("apparent_temperature", 20.0), ("humidity", 30.0), ("wind_speed", 40.0)],
)
def test_rf09_03_cada_metrica_evalua_su_propio_valor(metrica, valor):
    """RF09-03: con 4 valores distintos, la regla solo "ve" el de su métrica."""
    lectura = make_reading(temperature=10.0, apparent_temperature=20.0, humidity=30.0, wind_speed=40.0)

    # Solo el valor propio es a la vez >= y <= que él mismo; los de las otras métricas no.
    assert AlertRule(metric=metrica, operator=">=", threshold=valor).is_triggered(lectura)
    assert AlertRule(metric=metrica, operator="<=", threshold=valor).is_triggered(lectura)
    assert not AlertRule(metric=metrica, operator=">", threshold=valor).is_triggered(lectura)


@pytest.mark.parametrize(
    "ciudad_de_la_regla, ciudad, aplica",
    [
        (None, 1, True), (None, 2, True), (None, 99, True),
        (1, 1, True), (7, 7, True),
        (1, 2, False), (2, 1, False), (7, 99, False),
    ],
)
def test_rf09_04_una_regla_global_aplica_a_todas_y_la_de_ciudad_solo_a_la_suya(
    ciudad_de_la_regla, ciudad, aplica
):
    """RF09-04: ámbito de la regla (global o de esa ciudad)."""
    regla = AlertRule(metric="temperature", operator=">", threshold=30.0, city_id=ciudad_de_la_regla)

    assert regla.applies_to(ciudad) is aplica


def test_rf09_05_texto_de_la_regla_del_ejemplo_del_requisito():
    """RF09-05: temperature > 30 → «Temperatura > 30 °C» (ejemplo literal de RF-09)."""
    assert AlertRule(metric="temperature", operator=">", threshold=30.0).describe() == "Temperatura > 30 °C"


@pytest.mark.parametrize(
    "metrica, nombre, unidad",
    [
        ("temperature", "temperatura", "°C"),
        ("apparent_temperature", "sensación térmica", "°C"),
        ("humidity", "humedad", "%"),
        ("wind_speed", "viento", "km/h"),
    ],
)
def test_rf09_05_el_texto_incluye_el_nombre_y_la_unidad_de_la_metrica(metrica, nombre, unidad):
    """RF09-05: nombre de RF-04 y unidad de RNF-10 (°C, %, km/h); el texto exacto solo está fijado para temperatura."""
    texto = AlertRule(metric=metrica, operator=">=", threshold=45.0).describe()

    assert nombre in texto.lower()
    assert unidad in texto
    assert ">= 45" in texto


@pytest.mark.parametrize("operador", OPERADORES)
def test_rf09_05_el_texto_muestra_el_operador_y_el_umbral(operador):
    """RF09-05: «<Métrica> <operador> <umbral> <unidad>»."""
    texto = AlertRule(metric="temperature", operator=operador, threshold=30.0).describe()

    assert f"{operador} 30 " in texto


@pytest.mark.parametrize("umbral, esperado", [(-50.0, ["-50"]), (30.5, ["30.5", "30,5"])])
def test_rf09_05_umbrales_negativos_y_decimales_en_el_texto(umbral, esperado):
    """RF09-05: el umbral se muestra tal cual (el separador decimal no está fijado: punto o coma)."""
    texto = AlertRule(metric="temperature", operator=">", threshold=umbral).describe()

    assert any(forma in texto for forma in esperado)
