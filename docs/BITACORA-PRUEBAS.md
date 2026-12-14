# Bitácora de pruebas — MeteoMonitor

Registro de cada petición durante la creación del entorno de pruebas asistida por IA (Actividad 2). Una entrada por petición, solo con hechos.

---

### [T-01] Análisis de la aplicación y plan de pruebas: preguntas previas — 2026-12-14
- Objetivo: leer `docs/01-definicion.md`, `README.md`, `docs/BITACORA.md` y el código de `meteomonitor/`, y plantear como máximo 3 preguntas con una propuesta por defecto.
- Archivos: ninguno creado ni modificado. Repositorio en `develop` (8ba0011), sin cambios pendientes; el venv tiene Python 3.15.2 sin pytest ni Playwright.
- Preguntas: (1) el redondeo a 4 decimales de RF-02 y el máximo de 100 caracteres de RF-01 salen de las decisiones P-04 y P-05, no de 01-definicion; (2) RF-10 contradice RF-05 cuando la API está caída y la caché sigue vigente; (3) dependencias en `requirements-dev.txt`, bloqueo de red con `socket` y servidor e2e en un hilo.
- Problemas: ninguno.
- Estado: a la espera de las respuestas.

### [T-01b] Respuestas y creación del plan de pruebas — 2026-12-14
- Objetivo: crear `docs/02-plan-pruebas.md` y esta bitácora con las respuestas del usuario, sin código de pruebas.
- Archivos: `docs/02-plan-pruebas.md` y `docs/BITACORA-PRUEBAS.md` (creados). No se tocó `meteomonitor/` ni `docs/01-definicion.md`.
- Decisiones del usuario: se aceptan las 3 propuestas. Los casos de P-04 y P-05 llevan el origen marcado en la matriz; RF-10 se prueba con la lectura caducada, más el caso «API caída + caché vigente → caché sin aviso»; el e2e de RF-10 con `/api/dashboard` interceptado indica que solo verifica la interfaz.
- Contenido del plan: prioridades (6 Alta, 6 Media, 4 Baja), alcance, fixtures, 8 ambigüedades (A-1…A-8), matriz por RF/RNF con los casos límite pedidos, criterio de salida (cobertura ≥ 85 %) y 6 iteraciones (T-02…T-07).
- Hallazgo: en el modo demo Sevilla baja de 30 °C de noche y el viento de Tarifa varía entre unos 49 y 67 km/h; el e2e de alertas usará un reloj fijo (A-7).
- Git: rama `feature/t-01-plan-pruebas` desde `develop`, commit `[T-01]` y PR a `develop`.

### [T-02] Ajustes al plan y entorno de pruebas — 2026-12-14
- Objetivo: aplicar los 4 cambios del usuario al plan y crear el entorno (iteración 1), sin pruebas de funcionalidad.
- Plan: RNF-11 sube a Alta, RF-04 a Media, se elimina RNF08-01 (fuera de alcance) y se añaden RF05-08 y RF05-09 (CU-03 2a). Aviso: el PR #6 no estaba fusionado al empezar; se esperó a que el usuario lo hiciera.
- Archivos: `requirements-dev.txt` (pytest 9.2.0, pytest-cov 7.1.0, pytest-playwright 0.10.0, playwright 1.66.0), `pytest.ini`, `scripts/setup_tests.sh`, `scripts/run_tests.sh`, `tests/{conftest,fakes,network_guard}.py`, 3 archivos de prueba, sección «Pruebas» del README y `.gitignore`.
- Decisiones: el bloqueo cubre `connect`, `connect_ex` y `getaddrinfo`, y anota cada intento para fallar aunque se capture la excepción; los marcadores se asignan por carpeta; se añadió `network_guard.py` y `test_fakes.py`, que no estaban en el plan.
- Verificado: `setup_tests.sh` desde una copia limpia (venv nuevo); `pytest -m "not e2e"` → 11 en verde, cobertura 50 %; Chromium se lanza; con pruebas temporales (ya borradas) una red escondida tras un `except` y un archivo nuevo en `instance/` hacen fallar; hashes de `instance/` iguales antes y después.
- No verificado: ninguna prueba e2e (aún no hay); `--headed`; Linux; `setup_tests.sh` sin internet.

### [T-03] Pruebas unitarias — 2026-12-14
- Objetivo: iteración 2 del plan: RF04-02, RF08-01/02, RF09-01…05, RNF01-01…04, OpenMeteoClient (RF01-02/04/05, RF06-05, RF10-07/08) y DemoWeatherClient (RF13-01…04).
- Archivos creados: `tests/unit/test_models.py` (138 pruebas), `test_config.py` (49), `test_demo.py` (63) y `test_open_meteo.py` (65). Con las 9 anteriores, `-m unit` ejecuta 324: 322 en verde y 2 en rojo.
- Rojas (la app no cumple RNF-06 / RF-01; no se tocó): (1) `{"results": "texto"}` en geocoding devuelve `[]` en lugar de `ConnectionError`; (2) un resultado con `"name": null` aparece con el nombre «None» en lugar de descartarse (RF01-05).
- Decisiones: el texto exacto de `describe()` solo se fija para temperatura (ejemplo de RF-09); no se prueba el máximo/mínimo de `REFRESH_SECONDS` ni los booleanos distintos de 0/1 (no están en los requisitos); la alerta de Sevilla y Dubái se prueba a las 15:00 UTC en 4 fechas (A-7); Tarifa solo debe ser la de más viento.
- Cobertura con `-m unit`: models 95 %, config 99 %, providers 100 % (demo 100 %, open_meteo 100 %, base 100 %); total 60 %.
- No verificado: que las pruebas detecten errores inyectados (es T-05).

### [T-03b] Corrección de los 2 defectos encontrados por las pruebas unitarias — 2026-12-14
- Defecto 1 (RNF-06): con `{"results": "texto"}` o `{...}` en geocoding, `search_cities` devolvía `[]` en lugar de `ConnectionError`. Corrección en `open_meteo.py`: si `results` existe y no es una lista, lanza `ConnectionError`; si falta, sigue devolviendo `[]`.
- Defecto 2 (RF-01): un resultado con `"name": null` se devolvía con el nombre «None». Corrección: `_parse_city` descarta los nombres nulos o vacíos, como los que no tienen nombre o latitud.
- Las pruebas no se modificaron: `-m unit` pasa de 322 + 2 en rojo a 324 en verde; `-m "not e2e"` da 326 en verde. Cobertura de `open_meteo.py`: 97 % (líneas 47-48).
- `scripts/run_tests.sh`: el log sustituye la ruta del repositorio por `.` y la carpeta personal por `~` antes de guardarse; se limpiaron los 3 logs existentes y `grep "/Users/" docs/evidencias/*` no devuelve nada.
- Logs incluidos: `T-03_unit_con_fallos.log` (los 2 fallos, solo con la ruta limpiada), `pytest_unit.log` y `pytest_not_e2e.log` (tras la corrección).
- Observación: el `except (AttributeError, TypeError)` de `search_cities` ya no se puede alcanzar (`_parse_city` captura esos errores); no se quitó por no ampliar la corrección aprobada.

### [T-04] Pruebas de integración — 2026-12-14
- Objetivo: iteración 3 del plan (repositorio, servicio y API) y, aprobado por el usuario, quitar el `except (AttributeError, TypeError)` de `search_cities`, que tras T-03b era inalcanzable (`_parse_city` ya captura esos errores). Commit aparte `387b520`; `-m unit` sigue en 324 en verde.
- Archivos (285 pruebas): `test_repository.py` (21), `test_service.py` (28), `test_api_ciudades.py` (49), `test_api_panel.py` (25), `test_api_alertas.py` (62), `test_api_entradas_invalidas.py` (93), `test_arranque.py` (5), `test_humo.py` (2), más `tests/asserts.py` y `tests/integration/conftest.py`.
- Resultado: 277 en verde y 8 en rojo, todas RNF11-03 con el mismo defecto: un id que no cabe en un INTEGER de SQLite (≥ 2⁶³) en `DELETE /api/cities/<id>`, `GET /api/cities/<id>/history`, `DELETE /api/alerts/<id>` o `city_id` de `POST /api/alerts` lanza `OverflowError` y da un 500 en lugar de 404 o 400. No se tocó la app.
- Decisiones: `client_produccion` (sin propagar excepciones) para que un fallo salga como 500 y no como excepción de Python; los textos de error se comprueban solo como «en español» (palabras frecuentes), no literales, salvo los que fija el requisito; RF-01 a RF-12 se prueban con `fake_provider`, y el cliente real con `FakeSession` en RF10-06 y RF11-03.
- Cobertura con `-m "not e2e"` (609 pruebas): total 99 %; sin cubrir: `__init__` 21, 32-34, `controller` 61 (`index`, lo cubrirá el e2e), `config` 97, `models` 99, `repository` 108.
- Logs: `pytest_integration.log`, `pytest_not_e2e.log` y `pytest_unit.log` en `docs/evidencias/`, sin rutas locales. `instance/` sin cambios.
- No verificado: que las pruebas detecten errores inyectados (T-05); RNF-08 y la interfaz (e2e, T-06).

### [T-05] Corrección del id fuera de rango, comprobación del oráculo y ejecución completa — 2026-12-14
- Defecto corregido (RNF-11, hallado por RNF11-03 en T-04): un id ≥ 2⁶³ hacía que sqlite3 lanzara `OverflowError` (500). `controller.py` compara con `MAX_DB_ID = 2**63 - 1` antes de consultar: 404 en las 3 rutas con id y 400 en el `city_id` de `POST /api/alerts`. Las 8 pruebas pasan sin tocarlas. Commit `3f477b1`.
- `T-04_integration_con_fallos.log` no estaba en `docs/evidencias/`: se guardó con ese nombre la reejecución del usuario de `pytest_integration.log` (8 en rojo), que ya no tenía rutas locales.
- Oráculo (`70ffa8b`), errores introducidos uno a uno y revertidos con `git restore`: (a) `>` como `>=` → 8 en rojo (RF09-01, RF09-03); (b) caché sin TTL → 14 en rojo (RF05-01/04/05/06, RF10-04, RF04-01, RF12-01/02/04); (c) sin marca `offline` → 10 en rojo (RF10-01/02/03/05/06). Los 3 se detectan: no se añadieron pruebas.
- Debilidad: con (b), las pruebas de RF-12 fallan por un efecto secundario (cuentan también las 25 lecturas de la llamada a la API), no por la retención. Además, (a) solo lo detectan las unitarias.
- Ejecución completa `'not e2e'`: 609 en verde, cobertura 99 % (`T-05_not_e2e.log`). Sin cubrir, ninguna línea de prioridad Alta: `_utc_now`, el manejador de log, `index` (e2e), `HOST` vacío, `value_of` con métrica inválida y un `raise` defensivo del repositorio.
- No verificado: e2e (T-06).

### [T-06] Pruebas de interfaz con Playwright y cierre — 2026-12-14
- Objetivo: iteración 5 del plan (e2e en modo demo) y cierre: suite completa, estado final del plan y README desde un clon limpio. La aplicación no se tocó; las plantillas ya tenían selectores estables (ids y `aria-label`), no hizo falta `data-testid`.
- Archivos: `tests/e2e/conftest.py` (servidor demo en un hilo con BD temporal y reloj fijo a las 15:00 UTC; página que aborta peticiones fuera de 127.0.0.1, recoge la consola y guarda una captura) y `tests/e2e/test_interfaz.py` (13 pruebas: RF02-08, RF03-04 ×2, RF04-03, RF05-09, RF07-06, RF09-08, RF10-09, RF13-06, RNF09-01, RNF11-02, RNF13-01 y el flujo completo sin errores de consola). 13 capturas en `docs/evidencias/e2e/`.
- Resultado: 13 en verde en headless; suite completa 622 en verde, cobertura 99 % (`T-06_suite_completa.log`); `controller.py` al 100 % con el e2e. Ningún defecto nuevo.
- Plan: nuevo §10 con pruebas por tipo, cobertura, defectos corregidos (T-03b, T-05), oráculo, 10 limitaciones (incluidas las 2 del usuario: umbral solo en unitarias y RF-12 acoplado a la caché) y la matriz con los nombres reales; los 89 casos tienen prueba.
- Decisiones: el aviso de RF10-09 usa `/api/dashboard` interceptado y lo dice en el nombre; la consola y las peticiones externas se comprueban al terminar cada prueba (error de teardown si fallan); se verificó con pruebas temporales que ambas guardas hacen fallar.
- Clon limpio desde GitHub: setup, `unit` (324), `not e2e` (609), `e2e` (13), suite completa (622) e informe HTML funcionan siguiendo el README; sin rutas locales en los logs.
- No verificado: `--headed`; otros navegadores y sistemas. Nota: cada ejecución del e2e regenera las capturas (llevan la hora), y quedan como cambios sin confirmar en git.
