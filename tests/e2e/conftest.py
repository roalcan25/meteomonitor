"""Fixtures de las pruebas de interfaz (Playwright + Chromium) en modo demo.

- ``demo_server``: la app en modo demo (METEOMONITOR_DEMO=1) servida por werkzeug en un hilo,
  en ``127.0.0.1`` y un puerto libre, con BD demo temporal y el reloj fijo a media tarde (A-7).
- ``pagina``: una página de Chromium cuyo contexto aborta toda petición fuera de 127.0.0.1, que
  recoge los errores de la consola y, al terminar cada prueba, guarda una captura en
  ``docs/evidencias/e2e/`` y comprueba que no hubo errores de consola ni peticiones externas.
"""

from __future__ import annotations

import logging
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse

import pytest
from werkzeug.serving import make_server

from meteomonitor import create_app
from tests.fakes import FakeClock

CAPTURAS = Path(__file__).resolve().parents[2] / "docs" / "evidencias" / "e2e"
HOSTS_LOCALES = {"127.0.0.1", "localhost", "::1"}
# 15:00 UTC: en Sevilla y Dubái los datos sintéticos superan los 30 °C (A-7); en Madrid son las 16:00.
MEDIA_TARDE = datetime(2026, 12, 14, 15, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="session")
def browser_context_args(browser_context_args):
    return {**browser_context_args, "viewport": {"width": 1100, "height": 900}, "locale": "es-ES"}


@pytest.fixture
def demo_server(make_config):
    """App en modo demo en un hilo, con BD temporal y reloj fijo; se para al terminar la prueba."""
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    config = make_config(DEMO="1")
    reloj = FakeClock(MEDIA_TARDE)
    app = create_app(config, now=reloj.now)
    servidor = make_server("127.0.0.1", 0, app, threaded=True)
    hilo = threading.Thread(target=servidor.serve_forever, name="demo-server", daemon=True)
    hilo.start()
    try:
        yield SimpleNamespace(
            url=f"http://127.0.0.1:{servidor.server_port}", app=app, config=config, clock=reloj,
        )
    finally:
        servidor.shutdown()
        servidor.server_close()
        hilo.join(timeout=5)


class Pagina:
    """La página de Chromium más lo que ha pasado en ella (consola, peticiones y respuestas)."""

    def __init__(self, page, url: str) -> None:
        self.page = page
        self.url = url
        self.errores_de_consola: list[str] = []
        self.peticiones: list[str] = []
        self.respuestas: list[tuple[str, int]] = []
        self.peticiones_externas: list[str] = []

    def abrir(self) -> None:
        self.page.goto(self.url)

    def buscar_y_anadir(self, nombre: str) -> None:
        """CU-01: escribe el nombre, busca y pulsa «Añadir» en el resultado cuyo nombre es ``nombre``."""
        self.page.get_by_label("Nombre de la ciudad").fill(nombre)
        self.page.get_by_role("button", name="Buscar", exact=True).click()
        resultado = self.page.locator("#search-results li").filter(has_text=re.compile(rf"^{nombre},"))
        resultado.get_by_role("button", name="Añadir").click()

    def tarjeta(self, nombre: str):
        return self.page.locator("#cards article.card").filter(has=self.page.get_by_role("heading", name=nombre, exact=True))


@pytest.fixture
def pagina(context, demo_server, request):
    """Página de Chromium sin acceso fuera de 127.0.0.1; captura final y comprobaciones al terminar."""
    externas: list[str] = []

    def solo_local(route):
        if urlparse(route.request.url).hostname in HOSTS_LOCALES:
            route.continue_()
        else:
            externas.append(route.request.url)
            route.abort()

    context.route("**/*", solo_local)
    page = context.new_page()
    pagina = Pagina(page, demo_server.url)
    pagina.peticiones_externas = externas
    page.on("console", lambda mensaje: mensaje.type == "error" and pagina.errores_de_consola.append(mensaje.text))
    page.on("pageerror", lambda error: pagina.errores_de_consola.append(f"pageerror: {error}"))
    page.on("request", lambda peticion: pagina.peticiones.append(peticion.url))
    page.on("response", lambda respuesta: pagina.respuestas.append((respuesta.url, respuesta.status)))

    yield pagina

    CAPTURAS.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(CAPTURAS / f"{request.node.name}.png"), full_page=True)
    assert pagina.errores_de_consola == [], "La consola del navegador registró errores"
    assert externas == [], "El navegador intentó acceder fuera de 127.0.0.1"
