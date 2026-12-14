"""Aserciones compartidas por las pruebas de integración."""

from __future__ import annotations

import re

# Palabras muy frecuentes en español que no aparecen en los mensajes en inglés habituales.
PALABRAS_ESPANOL = frozenset({
    "el", "la", "los", "las", "de", "del", "que", "debe", "falta", "es", "en", "un", "una",
    "ya", "está", "existe", "ninguna", "campo", "caracteres", "escribe", "entre", "para",
    "con", "sin", "texto", "número", "entero", "ahora", "cuerpo", "objeto", "búsqueda",
})


def assert_error_en_espanol(response, status: int) -> str:
    """La respuesta tiene el código ``status`` y el cuerpo ``{"error": "<texto en español>"}``."""
    assert response.status_code == status, response.get_data(as_text=True)[:300]
    cuerpo = response.get_json()
    assert isinstance(cuerpo, dict) and set(cuerpo) == {"error"}, cuerpo
    mensaje = cuerpo["error"]
    assert isinstance(mensaje, str) and mensaje.strip(), cuerpo
    palabras = set(re.findall(r"[a-záéíóúñü]+", mensaje.lower()))
    assert palabras & PALABRAS_ESPANOL, f"El mensaje no parece estar en español: {mensaje!r}"
    return mensaje
