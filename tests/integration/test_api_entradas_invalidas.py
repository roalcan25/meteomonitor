"""RNF11-03: ninguna entrada inválida, en ninguna ruta, produce un error 5xx.

Resultado esperado (RNF-11 de docs/01-definicion.md y plan §6): respuesta 4xx; las
rutas cuya validación hace la propia app responden además con ``{"error": ...}``
en español, y las que resuelve el enrutado de Flask (id no numérico, método no
permitido) solo tienen que dar un 4xx. El cliente usado se comporta como en
producción: si la app lanzara una excepción sin controlar, la prueba vería un 500.
"""

import json

import pytest

from tests.asserts import assert_error_en_espanol

CIUDAD_BASE = {
    "name": "Valencia", "admin1": "Comunidad Valenciana", "country": "España",
    "latitude": 39.4699, "longitude": -0.3763, "timezone": "Europe/Madrid",
}
REGLA_BASE = {"metric": "temperature", "operator": ">", "threshold": 30, "city_id": None}
ID_ENORME = 2**63  # no cabe en un INTEGER de SQLite (el máximo es 2**63 - 1)


def ciudad(**cambios) -> str:
    return json.dumps({**CIUDAD_BASE, **cambios})


def ciudad_sin(clave: str) -> str:
    return json.dumps({k: v for k, v in CIUDAD_BASE.items() if k != clave})


def regla(**cambios) -> str:
    return json.dumps({**REGLA_BASE, **cambios})


def regla_sin(clave: str) -> str:
    return json.dumps({k: v for k, v in REGLA_BASE.items() if k != clave})


# (identificador, método, ruta, cuerpo en crudo, código esperado o None si solo se exige un 4xx)
ENTRADAS_INVALIDAS = [
    # --- POST /api/cities ---
    ("ciudad-no-es-json", "POST", "/api/cities", "esto no es json", 400),
    ("ciudad-cuerpo-vacio", "POST", "/api/cities", "", 400),
    ("ciudad-lista", "POST", "/api/cities", "[1, 2]", 400),
    ("ciudad-null", "POST", "/api/cities", "null", 400),
    ("ciudad-texto", "POST", "/api/cities", '"Valencia"', 400),
    ("ciudad-numero", "POST", "/api/cities", "123", 400),
    ("ciudad-objeto-vacio", "POST", "/api/cities", "{}", 400),
    ("ciudad-sin-name", "POST", "/api/cities", ciudad_sin("name"), 400),
    ("ciudad-name-vacio", "POST", "/api/cities", ciudad(name=""), 400),
    ("ciudad-name-solo-espacios", "POST", "/api/cities", ciudad(name="   "), 400),
    ("ciudad-name-numero", "POST", "/api/cities", ciudad(name=123), 400),
    ("ciudad-name-lista", "POST", "/api/cities", ciudad(name=["a"]), 400),
    ("ciudad-name-121-caracteres", "POST", "/api/cities", ciudad(name="x" * 121), 400),
    ("ciudad-country-numero", "POST", "/api/cities", ciudad(country=5), 400),
    ("ciudad-country-121-caracteres", "POST", "/api/cities", ciudad(country="x" * 121), 400),
    ("ciudad-admin1-objeto", "POST", "/api/cities", ciudad(admin1={"a": 1}), 400),
    ("ciudad-sin-latitud", "POST", "/api/cities", ciudad_sin("latitude"), 400),
    ("ciudad-latitud-texto", "POST", "/api/cities", ciudad(latitude="a"), 400),
    ("ciudad-latitud-null", "POST", "/api/cities", ciudad(latitude=None), 400),
    ("ciudad-latitud-booleana", "POST", "/api/cities", ciudad(latitude=True), 400),
    ("ciudad-latitud-lista", "POST", "/api/cities", ciudad(latitude=[1]), 400),
    ("ciudad-latitud-91", "POST", "/api/cities", ciudad(latitude=91), 400),
    ("ciudad-latitud-menos-91", "POST", "/api/cities", ciudad(latitude=-91), 400),
    ("ciudad-latitud-1e308", "POST", "/api/cities", ciudad(latitude=1e308), 400),
    ("ciudad-latitud-NaN", "POST", "/api/cities", ciudad(latitude=float("nan")), 400),
    ("ciudad-latitud-Infinity", "POST", "/api/cities", ciudad(latitude=float("inf")), 400),
    ("ciudad-latitud-1e999", "POST", "/api/cities", '{"name": "X", "latitude": 1e999, "longitude": 0, "timezone": "UTC"}', 400),
    ("ciudad-sin-longitud", "POST", "/api/cities", ciudad_sin("longitude"), 400),
    ("ciudad-longitud-texto", "POST", "/api/cities", ciudad(longitude="a"), 400),
    ("ciudad-longitud-181", "POST", "/api/cities", ciudad(longitude=181), 400),
    ("ciudad-longitud-menos-181", "POST", "/api/cities", ciudad(longitude=-181), 400),
    ("ciudad-longitud-NaN", "POST", "/api/cities", ciudad(longitude=float("nan")), 400),
    ("ciudad-sin-timezone", "POST", "/api/cities", ciudad_sin("timezone"), 400),
    ("ciudad-timezone-vacia", "POST", "/api/cities", ciudad(timezone=""), 400),
    ("ciudad-timezone-numero", "POST", "/api/cities", ciudad(timezone=5), 400),
    ("ciudad-timezone-con-espacio", "POST", "/api/cities", ciudad(timezone="Europe/Mad rid"), 400),
    ("ciudad-timezone-65-caracteres", "POST", "/api/cities", ciudad(timezone="a" * 65), 400),
    ("ciudad-timezone-con-simbolos", "POST", "/api/cities", ciudad(timezone="Europe/Madrid;DROP"), 400),
    # --- POST /api/alerts ---
    ("regla-no-es-json", "POST", "/api/alerts", "esto no es json", 400),
    ("regla-lista", "POST", "/api/alerts", "[1, 2]", 400),
    ("regla-null", "POST", "/api/alerts", "null", 400),
    ("regla-objeto-vacio", "POST", "/api/alerts", "{}", 400),
    ("regla-sin-metric", "POST", "/api/alerts", regla_sin("metric"), 400),
    ("regla-sin-operator", "POST", "/api/alerts", regla_sin("operator"), 400),
    ("regla-sin-threshold", "POST", "/api/alerts", regla_sin("threshold"), 400),
    ("regla-metric-pressure", "POST", "/api/alerts", regla(metric="pressure"), 400),
    ("regla-metric-numero", "POST", "/api/alerts", regla(metric=5), 400),
    ("regla-metric-null", "POST", "/api/alerts", regla(metric=None), 400),
    ("regla-operator-igual", "POST", "/api/alerts", regla(operator="=="), 400),
    ("regla-operator-lista", "POST", "/api/alerts", regla(operator=[">"]), 400),
    ("regla-threshold-texto", "POST", "/api/alerts", regla(threshold="30"), 400),
    ("regla-threshold-booleano", "POST", "/api/alerts", regla(threshold=True), 400),
    ("regla-threshold-null", "POST", "/api/alerts", regla(threshold=None), 400),
    ("regla-threshold-NaN", "POST", "/api/alerts", regla(threshold=float("nan")), 400),
    ("regla-threshold-Infinity", "POST", "/api/alerts", regla(threshold=float("inf")), 400),
    ("regla-threshold-1e999", "POST", "/api/alerts", '{"metric": "temperature", "operator": ">", "threshold": 1e999}', 400),
    ("regla-city_id-texto", "POST", "/api/alerts", regla(city_id="1"), 400),
    ("regla-city_id-booleano", "POST", "/api/alerts", regla(city_id=True), 400),
    ("regla-city_id-decimal", "POST", "/api/alerts", regla(city_id=1.5), 400),
    ("regla-city_id-inexistente", "POST", "/api/alerts", regla(city_id=999), 400),
    ("regla-city_id-negativo", "POST", "/api/alerts", regla(city_id=-1), 400),
    ("regla-city_id-enorme-2e63", "POST", "/api/alerts", regla(city_id=ID_ENORME), 400),
    ("regla-city_id-enorme-1e30", "POST", "/api/alerts", regla(city_id=10**30), 400),
    # --- GET /api/cities/search ---
    ("busqueda-sin-q", "GET", "/api/cities/search", None, 400),
    ("busqueda-q-vacia", "GET", "/api/cities/search?q=", None, 400),
    ("busqueda-q-un-espacio", "GET", "/api/cities/search?q=%20", None, 400),
    ("busqueda-q-1-caracter", "GET", "/api/cities/search?q=a", None, 400),
    ("busqueda-q-101-caracteres", "GET", "/api/cities/search?q=" + "a" * 101, None, 400),
    # --- GET /api/cities/<id>/history ---
    ("historico-hours-0", "GET", "/api/cities/1/history?hours=0", None, 400),
    ("historico-hours-169", "GET", "/api/cities/1/history?hours=169", None, 400),
    ("historico-hours-negativo", "GET", "/api/cities/1/history?hours=-1", None, 400),
    ("historico-hours-texto", "GET", "/api/cities/1/history?hours=abc", None, 400),
    ("historico-hours-vacio", "GET", "/api/cities/1/history?hours=", None, 400),
    ("historico-hours-decimal", "GET", "/api/cities/1/history?hours=1.5", None, 400),
    ("historico-hours-enorme", "GET", "/api/cities/1/history?hours=99999999999999999999", None, 400),
    ("historico-ciudad-inexistente", "GET", "/api/cities/999/history", None, 404),
    ("historico-ciudad-id-enorme-2e63", "GET", f"/api/cities/{ID_ENORME}/history", None, 404),
    ("historico-ciudad-id-enorme-1e30", "GET", f"/api/cities/{10**30}/history", None, 404),
    # --- DELETE con id inexistente o enorme ---
    ("borrar-ciudad-inexistente", "DELETE", "/api/cities/999", None, 404),
    ("borrar-ciudad-id-enorme-2e63", "DELETE", f"/api/cities/{ID_ENORME}", None, 404),
    ("borrar-ciudad-id-enorme-1e30", "DELETE", f"/api/cities/{10**30}", None, 404),
    ("borrar-regla-inexistente", "DELETE", "/api/alerts/999", None, 404),
    ("borrar-regla-id-enorme-2e63", "DELETE", f"/api/alerts/{ID_ENORME}", None, 404),
    ("borrar-regla-id-enorme-1e30", "DELETE", f"/api/alerts/{10**30}", None, 404),
    # --- Rutas que resuelve el enrutado de Flask: solo se exige un 4xx ---
    ("ruta-borrar-ciudad-id-no-numerico", "DELETE", "/api/cities/abc", None, None),
    ("ruta-borrar-ciudad-id-negativo", "DELETE", "/api/cities/-1", None, None),
    ("ruta-historico-id-decimal", "GET", "/api/cities/1.5/history", None, None),
    ("ruta-borrar-regla-id-no-numerico", "DELETE", "/api/alerts/abc", None, None),
    ("ruta-put-en-ciudades", "PUT", "/api/cities", "{}", None),
    ("ruta-post-en-dashboard", "POST", "/api/dashboard", "{}", None),
    ("ruta-delete-en-status", "DELETE", "/api/status", None, None),
    ("ruta-inexistente", "GET", "/api/no-existe", None, None),
]


@pytest.mark.parametrize(
    "metodo, ruta, cuerpo, codigo",
    [pytest.param(m, r, c, k, id=i) for i, m, r, c, k in ENTRADAS_INVALIDAS],
)
def test_rnf11_03_ninguna_entrada_invalida_da_un_error_5xx(client_produccion, metodo, ruta, cuerpo, codigo):
    """RNF11-03: 4xx siempre; si la validación es de la app, ``{"error": ...}`` en español y el código esperado."""
    respuesta = client_produccion.open(
        ruta, method=metodo, data=cuerpo, content_type="application/json" if cuerpo is not None else None
    )

    assert respuesta.status_code < 500, f"{metodo} {ruta} dio {respuesta.status_code}"
    assert 400 <= respuesta.status_code < 500
    if codigo is not None:
        assert_error_en_espanol(respuesta, codigo)


def test_rnf11_03_tras_todas_las_entradas_invalidas_la_app_sigue_en_pie(client_produccion):
    """RNF11-03: después de las entradas inválidas no queda nada guardado y las rutas siguen respondiendo."""
    for _, metodo, ruta, cuerpo, _ in ENTRADAS_INVALIDAS:
        client_produccion.open(ruta, method=metodo, data=cuerpo, content_type="application/json" if cuerpo else None)

    assert client_produccion.get("/health").status_code == 200
    assert client_produccion.get("/api/cities").get_json() == []
    assert client_produccion.get("/api/alerts").get_json() == []
