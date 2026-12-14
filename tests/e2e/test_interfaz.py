"""Pruebas de interfaz (Playwright, Chromium) sobre el modo demo.

Casos del plan: RF02-08, RF03-04, RF04-03, RF05-09, RF07-06, RF09-08, RF10-09,
RF13-06, RNF09-01, RNF11-02, RNF13-01 y la consola sin errores durante cada flujo
(E2E-CON). Resultado esperado: criterios de aceptación de RF-02 a RF-13, casos de uso
CU-01 a CU-04 y CU-07, y RNF-09, RNF-10, RNF-11 y RNF-13 de docs/01-definicion.md. El reloj
del servidor está fijo a las 15:00 UTC (16:00 en Madrid); al terminar cada prueba, el fixture
``pagina`` guarda una captura y exige consola sin errores y ninguna petición fuera de 127.0.0.1.
"""

import re
from datetime import datetime, timezone

from playwright.sync_api import expect

HORA_LOCAL_DE_LA_LECTURA = "16:00"  # 15:00 UTC en Madrid (UTC+1)


def como_en_la_interfaz(valor: float) -> str:
    """Número como lo muestra la interfaz: coma decimal y como mucho un decimal."""
    return f"{valor:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def datos_de_la_api(pagina, nombre: str) -> dict:
    """Elemento de ``/api/dashboard`` de una ciudad (la interfaz tiene que mostrar lo que dice la API)."""
    panel = pagina.page.request.get(f"{pagina.url}/api/dashboard").json()
    return next(elemento for elemento in panel if elemento["city"]["name"] == nombre)


# --- CU-01 / RF-02 / RF-04: buscar, añadir y ver la tarjeta ---------------------------------------

def test_rf02_08_buscar_sevilla_y_anadirla_muestra_su_tarjeta(pagina):
    """RF02-08 / CU-01: aparece la tarjeta de Sevilla en el panel y la lista de resultados se limpia."""
    pagina.abrir()

    pagina.buscar_y_anadir("Sevilla")

    expect(pagina.tarjeta("Sevilla")).to_have_count(1)
    expect(pagina.tarjeta("Sevilla")).to_contain_text("Andalucía, España")
    expect(pagina.page.locator("#search-results li")).to_have_count(0)


def test_rf04_03_la_tarjeta_muestra_los_5_datos_con_sus_unidades_y_el_estado_en_espanol(pagina):
    """RF04-03: temperatura °C, sensación °C, humedad %, viento km/h y estado del cielo en español; hora local."""
    pagina.abrir()
    pagina.buscar_y_anadir("Sevilla")
    tarjeta = pagina.tarjeta("Sevilla")
    expect(tarjeta).to_have_count(1)

    lectura = datos_de_la_api(pagina, "Sevilla")["reading"]

    texto = tarjeta.inner_text()
    assert f"{como_en_la_interfaz(lectura['temperature'])} °C" in texto
    assert f"{como_en_la_interfaz(lectura['apparent_temperature'])} °C" in texto
    assert f"{como_en_la_interfaz(lectura['humidity'])} %" in texto
    assert f"{como_en_la_interfaz(lectura['wind_speed'])} km/h" in texto
    for etiqueta in ("Temperatura", "Sensación térmica", "Humedad", "Viento"):
        assert etiqueta in texto
    estado = tarjeta.locator(".sky").inner_text()
    assert estado == lectura["weather_text"]
    assert re.fullmatch(r"[A-Za-zÁÉÍÓÚáéíóúñ ]{3,}", estado), f"estado del cielo no es texto en español: {estado!r}"
    assert f"Lectura de las {HORA_LOCAL_DE_LA_LECTURA} (hora local)" in texto  # RNF-10: hora de la ciudad


# --- CU-03: panel vacío --------------------------------------------------------------------------------

def test_rf05_09_el_panel_vacio_invita_a_buscar_una_ciudad(pagina):
    """RF05-09 / CU-03 2a: sin favoritas aparece la invitación, que desaparece al añadir una."""
    pagina.abrir()

    invitacion = pagina.page.locator("#cards-empty")
    expect(invitacion).to_be_visible()
    expect(invitacion).to_have_text("No hay ciudades favoritas. Busca una ciudad y pulsa «Añadir».")
    expect(pagina.page.locator("#cards article.card")).to_have_count(0)

    pagina.buscar_y_anadir("Sevilla")

    expect(pagina.tarjeta("Sevilla")).to_have_count(1)
    expect(invitacion).to_be_hidden()


# --- CU-04 / RF-07: gráfica ------------------------------------------------------------------------------

def test_rf07_06_al_seleccionar_la_tarjeta_se_dibuja_la_grafica_de_24_horas(pagina):
    """RF07-06: gráfica de temperatura de las últimas 24 h con el eje en la hora local de la ciudad."""
    pagina.abrir()
    pagina.buscar_y_anadir("Sevilla")
    expect(pagina.tarjeta("Sevilla")).to_have_count(1)
    expect(pagina.page.locator("#chart-section")).to_be_hidden()

    pagina.page.get_by_role("button", name="Ver la gráfica de Sevilla").click()

    expect(pagina.page.locator("#chart-section")).to_be_visible()
    expect(pagina.page.locator("#chart-title")).to_have_text("Temperatura en Sevilla, últimas 24 h")
    expect(pagina.page.locator("#chart-note")).to_be_hidden()  # hay 2 o más lecturas
    pagina.page.wait_for_function(
        """() => {
            const c = document.getElementById('chart');
            if (!c || !c.width) return false;
            const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
            for (let i = 3; i < d.length; i += 4) if (d[i] !== 0) return true;
            return false;
        }"""
    )
    etiquetas = pagina.page.evaluate("Chart.getChart('chart').data.labels")
    puntos = pagina.page.evaluate("Chart.getChart('chart').data.datasets[0].data")
    assert len(puntos) >= 20 and len(etiquetas) == len(puntos)
    assert etiquetas[-1] == HORA_LOCAL_DE_LA_LECTURA
    # Una etiqueta por hora, de más antigua a más reciente y terminando en la hora local de la lectura (16:00).
    esperadas = [f"{(16 - (len(etiquetas) - 1 - i)) % 24:02d}:00" for i in range(len(etiquetas))]
    assert etiquetas == esperadas


# --- CU-05 / RF-08 / RF-09: alertas ------------------------------------------------------------------------

def test_rf09_08_la_alerta_marca_la_tarjeta_y_al_borrar_la_regla_la_marca_desaparece(pagina):
    """RF09-08: «Temperatura > 30 °C» marca la tarjeta de Sevilla; una regla no cumplida no; al borrarla se quita."""
    page = pagina.page
    pagina.abrir()
    pagina.buscar_y_anadir("Sevilla")
    tarjeta = pagina.tarjeta("Sevilla")
    expect(tarjeta).to_have_count(1)

    def crear_regla(umbral: str) -> None:
        page.locator("#alert-metric").select_option("temperature")
        page.locator("#alert-operator").select_option(">")
        page.locator("#alert-threshold").fill(umbral)
        page.get_by_role("button", name="Crear alerta").click()

    crear_regla("80")  # no se cumple
    expect(page.locator("#rules li")).to_have_count(1)
    expect(tarjeta).not_to_have_class(re.compile(r"\balerting\b"))

    crear_regla("30")  # se cumple: Sevilla supera los 30 °C a esta hora
    expect(page.locator("#rules li")).to_have_count(2)
    expect(tarjeta).to_have_class(re.compile(r"\balerting\b"))
    expect(tarjeta.locator("ul.alerts li")).to_have_text(["Temperatura > 30 °C"])
    expect(page.locator("#rules")).to_contain_text("Temperatura > 30 °C — todas las ciudades")

    page.get_by_role("button", name="Eliminar la regla Temperatura > 30 °C", exact=True).click()

    expect(page.locator("#rules li")).to_have_count(1)
    expect(tarjeta).not_to_have_class(re.compile(r"\balerting\b"))
    expect(tarjeta.locator("ul.alerts")).to_have_count(0)


# --- CU-02 / RF-03: eliminar ---------------------------------------------------------------------------------

def test_rf03_04_eliminar_aceptando_la_confirmacion_quita_la_tarjeta(pagina):
    """RF03-04 / CU-02: la app pide confirmación y, al aceptar, la ciudad desaparece del panel."""
    pagina.abrir()
    pagina.buscar_y_anadir("Sevilla")
    expect(pagina.tarjeta("Sevilla")).to_have_count(1)
    mensajes = []
    pagina.page.once("dialog", lambda dialogo: (mensajes.append(dialogo.message), dialogo.accept()))

    pagina.page.get_by_role("button", name="Eliminar Sevilla", exact=True).click()

    expect(pagina.tarjeta("Sevilla")).to_have_count(0)
    expect(pagina.page.locator("#cards-empty")).to_be_visible()
    assert mensajes == ["¿Eliminar Sevilla de las favoritas?"]
    assert pagina.page.request.get(f"{pagina.url}/api/cities").json() == []


def test_rf03_04_cancelar_la_confirmacion_no_borra_nada(pagina):
    """RF03-04 / CU-02 2a: si el usuario cancela, la ciudad sigue en el panel y en la API."""
    pagina.abrir()
    pagina.buscar_y_anadir("Sevilla")
    expect(pagina.tarjeta("Sevilla")).to_have_count(1)
    pagina.page.once("dialog", lambda dialogo: dialogo.dismiss())

    pagina.page.get_by_role("button", name="Eliminar Sevilla", exact=True).click()

    expect(pagina.tarjeta("Sevilla")).to_have_count(1)
    assert [c["name"] for c in pagina.page.request.get(f"{pagina.url}/api/cities").json()] == ["Sevilla"]


# --- CU-06 / RF-10: aviso de sin conexión (solo la interfaz) ---------------------------------------------------

def test_rf10_09_ui_aviso_sin_conexion_solo_interfaz(pagina):
    """RF10-09: solo verifica CÓMO LA INTERFAZ MUESTRA el aviso, no la resiliencia del servidor.

    ``/api/dashboard`` está interceptado con una respuesta ``offline`` fabricada; que el servidor
    produzca esa respuesta cuando la API externa falla se prueba en integración (RF10-01 a RF10-06).
    """
    observada = int(datetime(2026, 12, 14, 14, 7, tzinfo=timezone.utc).timestamp())  # 15:07 en Madrid
    ciudad = {"name": "Sevilla", "admin1": "Andalucía", "country": "España", "latitude": 37.3891,
              "longitude": -5.9845, "timezone": "Europe/Madrid"}
    sin_datos = {**ciudad, "name": "Tarifa", "latitude": 36.0143, "longitude": -5.6044}
    panel = [
        {"city": {**ciudad, "id": 1},
         "reading": {"observed_at": observada, "temperature": 21.5, "apparent_temperature": 20.0, "humidity": 55,
                     "wind_speed": 12.5, "weather_code": 3, "weather_text": "Nublado"},
         "source": "stored", "offline": True, "triggered_alerts": []},
        {"city": {**sin_datos, "id": 2}, "reading": None, "source": "none", "offline": True,
         "triggered_alerts": [], "error": "Sin datos disponibles para esta ciudad."},
    ]
    pagina.page.route("**/api/dashboard", lambda route: route.fulfill(json=panel))

    pagina.abrir()

    con_datos, vacia = pagina.tarjeta("Sevilla"), pagina.tarjeta("Tarifa")
    expect(con_datos.locator("p.warn")).to_have_text("Sin conexión, datos de 15:07")  # hora local de la ciudad
    expect(con_datos).to_contain_text("Nublado")
    expect(vacia.locator("p.warn")).to_have_text("Sin datos disponibles para esta ciudad.")


# --- CU-07 / RF-13: modo demo ---------------------------------------------------------------------------------------

def test_rf13_06_el_distintivo_modo_demo_y_ninguna_peticion_fuera_de_127_0_0_1(pagina):
    """RF13-06: cabecera «MODO DEMO» y, tras buscar y añadir una ciudad, solo peticiones a 127.0.0.1."""
    pagina.abrir()

    expect(pagina.page.locator("#demo-badge")).to_have_text("MODO DEMO")
    expect(pagina.page.locator("#demo-badge")).to_be_visible()
    pagina.buscar_y_anadir("Sevilla")
    expect(pagina.tarjeta("Sevilla")).to_have_count(1)

    assert pagina.peticiones, "no se registró ninguna petición"
    assert all(u.startswith(pagina.url) or u.startswith("data:") for u in pagina.peticiones), pagina.peticiones
    assert pagina.peticiones_externas == []


# --- RNF-09 / RNF-11 / RNF-13 -----------------------------------------------------------------------------------------

def test_rnf09_01_chart_js_sale_de_static_vendor_y_no_hay_ninguna_peticion_a_un_cdn(pagina):
    """RNF09-01: Chart.js y el resto de recursos se sirven desde el mismo origen (``/static/``)."""
    pagina.abrir()
    expect(pagina.page.locator("#cards-empty")).to_be_visible()

    chart = [estado for url, estado in pagina.respuestas if url == f"{pagina.url}/static/vendor/chart.umd.min.js"]
    assert chart == [200]
    assert all(u.startswith(pagina.url) or u.startswith("data:") for u in pagina.peticiones), pagina.peticiones
    scripts = pagina.page.eval_on_selector_all("script[src]", "nodos => nodos.map(n => n.getAttribute('src'))")
    assert scripts and all(src.startswith("/static/") for src in scripts), scripts
    assert pagina.page.evaluate("typeof Chart") == "function"


def test_rnf11_02_un_nombre_con_html_se_muestra_como_texto_y_no_se_interpreta(pagina):
    """RNF11-02: ``<b>x</b>`` y un ``<img onerror>`` en los datos de una ciudad salen literales (``textContent``)."""
    dialogos = []
    pagina.page.on("dialog", lambda dialogo: (dialogos.append(dialogo.message), dialogo.dismiss()))
    respuesta = pagina.page.request.post(f"{pagina.url}/api/cities", data={
        "name": "<b>x</b>", "country": "<img src=x onerror=alert(1)>", "admin1": "<i>y</i>",
        "latitude": 10.5, "longitude": 20.5, "timezone": "Europe/Madrid",
    })
    assert respuesta.status == 201

    pagina.abrir()

    tarjeta = pagina.page.locator("#cards article.card")
    expect(tarjeta).to_have_count(1)
    expect(tarjeta.locator("h3")).to_have_text("<b>x</b>")
    expect(tarjeta).to_contain_text("<i>y</i>, <img src=x onerror=alert(1)>")
    expect(tarjeta.locator("b, i, img")).to_have_count(0)
    assert dialogos == []


def test_rnf13_01_el_pie_indica_la_atribucion_a_open_meteo_con_enlace(pagina):
    """RNF13-01: «Datos meteorológicos: Open-Meteo.com» con enlace a https://open-meteo.com/."""
    pagina.abrir()

    pie = pagina.page.locator("footer")
    expect(pie).to_contain_text("Datos meteorológicos: Open-Meteo.com")
    enlace = pie.get_by_role("link", name="Open-Meteo.com")
    expect(enlace).to_be_visible()
    expect(enlace).to_have_attribute("href", "https://open-meteo.com/")


# --- Consola sin errores durante un flujo completo (E2E-CON) -------------------------------------------------------------

def test_e2e_con_el_flujo_completo_no_registra_errores_en_la_consola(pagina):
    """E2E-CON (RNF-10, RF-13): buscar, añadir, ver la gráfica, crear y borrar una alerta y eliminar la ciudad."""
    page = pagina.page
    pagina.abrir()
    pagina.buscar_y_anadir("Sevilla")
    expect(pagina.tarjeta("Sevilla")).to_have_count(1)
    page.get_by_role("button", name="Ver la gráfica de Sevilla").click()
    expect(page.locator("#chart-section")).to_be_visible()
    page.locator("#alert-threshold").fill("30")
    page.get_by_role("button", name="Crear alerta").click()
    expect(pagina.tarjeta("Sevilla")).to_have_class(re.compile(r"\balerting\b"))
    page.get_by_role("button", name="Eliminar la regla Temperatura > 30 °C", exact=True).click()
    expect(page.locator("#rules-empty")).to_be_visible()
    page.once("dialog", lambda dialogo: dialogo.accept())
    page.get_by_role("button", name="Eliminar Sevilla", exact=True).click()
    expect(pagina.tarjeta("Sevilla")).to_have_count(0)
    expect(page.locator("#chart-section")).to_be_hidden()

    assert pagina.errores_de_consola == []
    assert pagina.peticiones_externas == []
