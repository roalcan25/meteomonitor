# MeteoMonitor — Plan de pruebas (Actividad 2)

> Documento previo a escribir las pruebas. Fecha: 2026-12-14.
> Fuente de verdad: [01-definicion.md](01-definicion.md) (RF, RNF, criterios de aceptación y casos de uso).
> El resultado esperado de cada caso sale del requisito; el código solo se usa para saber cómo invocar cada parte.
> Si una prueba falla porque el código no cumple el requisito, no se adapta la prueba: se informa y decide el usuario.
> Estado final de la ejecución en el §10 (T-06).
> Revisado en T-02: RNF-11 sube a Alta, RF-04 a Media, se elimina RNF08-01 (fuera del alcance) y se añade el caso de CU-03 2a (RF05-08 y RF05-09).

---

## 1. Funcionalidades críticas y prioridad

| Prioridad | Funcionalidad | RF / RNF | Justificación (impacto y riesgo) |
|-----------|---------------|----------|----------------------------------|
| **Alta** | Evaluación de alertas por umbral y marcado en el panel | RF-08, RF-09 | Es el valor diferencial de la app. Un error de frontera (`>` frente a `>=`) es silencioso: el usuario no ve una alerta que debería ver, o ve una falsa. |
| **Alta** | Caché por TTL del tiempo actual | RF-05, RNF-07 | Si falla, la app llama a la API en cada refresco (riesgo de superar el límite de Open-Meteo) o muestra datos caducados. Depende del reloj: difícil de comprobar a mano. |
| **Alta** | Resiliencia ante la API caída o con respuestas rotas | RF-10, RNF-06 | Requisito de diseño explícito («no romperse»). Un fallo aquí produce errores 500 o un panel vacío justo cuando no hay red. |
| **Alta** | Alta, duplicado y baja de favoritas (con borrado en cascada) | RF-02, RF-03 | Integridad de datos: duplicados, lecturas o reglas huérfanas tras borrar una ciudad. |
| **Alta** | Persistencia de lecturas y carga inicial de 24 h | RF-06 | Sin lecturas no hay histórico, caché ni modo sin conexión. Riesgo de duplicar lecturas del mismo instante. |
| **Alta** | Búsqueda de ciudades y validación de `q` | RF-01 | Puerta de entrada de la app; contiene casos límite de longitud. |
| **Alta** | Validación de entradas y SQL parametrizado | RNF-11 | Una entrada inválida en cualquier ruta (ciudades, alertas, `hours`, `q`) nunca debe dar 500: es el contrato con el frontend y la seguridad básica, y se prueba barato con `parametrize`. *(Sube de Media a Alta en T-02.)* |
| **Media** | Retención del histórico (purga de más de 7 días) | RF-12 | Un error de frontera borra datos recientes (irrecuperable) o deja crecer la BD. Impacto menor en el uso diario. |
| **Media** | Búsqueda sin conexión (503) | RF-11 | Error controlado; el resto de la app debe seguir funcionando. |
| **Media** | Histórico para la gráfica (`/history`) | RF-07 | Validación de `hours` y orden de las lecturas; el dibujo lo hace Chart.js. |
| **Media** | Modo demo sin red | RF-13 | Es el modo en que se presenta la app y en el que corren las pruebas de interfaz. |
| **Media** | Configuración por entorno y BD autocreada | RNF-01, RNF-04 | Si falla, la app no arranca. Ya se verificó a mano en el desarrollo. |
| **Media** | Formato del tiempo actual (5 datos y texto WMO) | RF-04 | Un código WMO poco frecuente mal traducido pasaría desapercibido, pero no es lógica de negocio. *(Sube de Baja a Media en T-02.)* |
| **Baja** | Refresco automático del navegador | RF-05 (cliente) | Lo hace `setInterval`; difícil de romper sin notarlo. |
| **Baja** | Atribución, frontend sin CDN | RNF-13, RNF-09 | Requisitos de licencia y de despliegue; se comprueban de paso en el e2e. |

---

## 2. Alcance y objetivos

**Objetivos:**
1. Verificar de forma automática y repetible los criterios de aceptación de RF-01 a RF-13 y los RNF comprobables.
2. Cubrir los casos límite de las funcionalidades de prioridad Alta y Media.
3. Que las pruebas no dependan de la red ni del reloj del sistema, ni toquen la BD real de `instance/`.
4. Tener evidencias (logs, cobertura y capturas) de cada iteración.

**Dentro del alcance:** el paquete `meteomonitor/` (modelos, configuración, proveedores, repositorio, servicio y controlador) y la interfaz web en modo demo.

**Fuera del alcance:**

| Qué | Por qué |
|-----|---------|
| La API real de Open-Meteo (contrato, disponibilidad, latencia) | Las pruebas no pueden usar la red. Se simulan sus respuestas, incluidas las rotas y el 429. |
| RNF-02 (gunicorn) y RNF-03 (sin procesos en segundo plano) | Son propiedades de diseño y de despliegue. RNF-02 se verificó a mano en P-09; RNF-03 se comprueba revisando el código. |
| RNF-08 (panel en < 500 ms con 10 favoritas en caché) | Una prueba de tiempo en local es frágil (depende de la máquina y de su carga) y aporta poco con un solo usuario. *(Eliminada del plan en T-02.)* |
| RNF-05 (diseño testeable) | No se prueba aparte: las propias fixtures, que inyectan proveedor, repositorio y reloj, lo demuestran. |
| RNF-12 (dependencias mínimas) y RNF-14 (PEP 8, capas) | Se comprueban por inspección; no hay linter en el alcance. |
| RNF-10 (aspecto visual y diseño *responsive*) | No se hacen pruebas visuales ni de varios tamaños de pantalla. El idioma y las unidades sí se comprueban. |
| Concurrencia (varios hilos o procesos sobre SQLite) | Limitación aceptada en 01-definicion (un solo usuario y un solo proceso). |
| Selector de 48 h / 7 días de la gráfica, pronóstico, notificaciones | Están fuera del alcance de la aplicación (§1 y §9). |
| Navegadores distintos de Chromium, Windows | No hay tiempo en la entrega; Chromium cubre el flujo principal. |
| Desconectar el wifi de verdad (RF-13 a) | Se sustituye por el bloqueo de red de las pruebas y del navegador, que es reproducible. |

---

## 3. Tipos de prueba

| Tipo | Qué se prueba | Cómo | Marcador |
|------|---------------|------|----------|
| **Unitarias** | `AlertRule`, `Reading` (texto WMO, `value_of`), `City`, `Config.from_env`, `OpenMeteoClient` y `DemoWeatherClient` | Objetos aislados, sin BD ni Flask. `OpenMeteoClient` recibe una sesión HTTP falsa (el constructor acepta `session`), así que nunca sale a la red. | `unit` |
| **Integración** | `ReadingRepository` con SQLite temporal; `WeatherService` con repositorio real, proveedor falso y reloj falso; API JSON con el cliente de pruebas de Flask sobre `create_app` | BD en `tmp_path` (una por prueba). La app se crea con `create_app(config, provider, now=...)`. | `integration` |
| **Interfaz (e2e)** | Flujos de los casos de uso en el navegador, en modo demo | Playwright (Chromium) contra un servidor real en un hilo, con BD demo temporal. | `e2e` |

---

## 4. Diseño del entorno

**Herramientas:** `pytest`, `pytest-cov` y `pytest-playwright` (Chromium), con versiones fijadas en un `requirements-dev.txt` aparte. El `requirements.txt` de la app no se toca (RNF-12). Chromium se descarga una sola vez con `playwright install chromium`; esa descarga es instalación, no parte de las pruebas.

**Estructura:**

```
tests/
├── conftest.py          # fixtures comunes, marcadores por carpeta y guardas (red e instance/)
├── network_guard.py     # bloqueo de red: NetworkGuard y NetworkBlockedError
├── fakes.py             # FakeWeatherProvider, FakeClock, FakeSession (sin lógica de la app) y constructores de datos
├── __init__.py          # (también en unit/, integration/ y e2e/, para poder importar tests.fakes)
├── unit/
├── integration/
└── e2e/
    └── conftest.py      # servidor demo en un hilo + navegador sin red externa
```

Configuración de pytest con `testpaths = tests`, los marcadores `unit`, `integration` y `e2e` y la cobertura sobre el paquete `meteomonitor`.

**Fixtures:**

| Fixture | Qué hace |
|---------|----------|
| `fake_clock` | Reloj controlable: devuelve un `datetime` UTC fijo (2026-12-14 12:00:00 UTC) y tiene `advance(seconds=...)`. Se inyecta como `now`. |
| `fake_provider` | `FakeWeatherProvider(WeatherProvider)`: devuelve ciudades y lecturas programadas, puede lanzar `ConnectionError` cuando se le pide y **cuenta las llamadas** a `search_cities` y `get_weather` (y guarda el `limit` recibido). |
| `fake_session` | Sesión HTTP falsa para `OpenMeteoClient`: devuelve respuestas programadas (código, JSON o texto) o lanza excepciones de `requests` (timeout, conexión). Guarda los parámetros y el `timeout` de cada `get`. |
| `test_config` / `make_config` | `Config.from_env({...})` con un diccionario propio (no lee `os.environ`): BD en `tmp_path`, TTL 600 s, retención 7 días y URLs de API a `http://127.0.0.1:9/` por si algo se escapara. `make_config(CACHE_TTL_SECONDS="60")` devuelve otra con valores cambiados. |
| `repository` | `ReadingRepository` sobre una BD en `tmp_path`, con el esquema creado. |
| `app` / `client` / `make_app` | `create_app(test_config, provider=fake_provider, repository=repository, now=fake_clock.now)` y su `test_client()`. `make_app(config=..., provider=...)` crea otra con otras piezas. |
| `demo_server` (e2e) | `create_app` en modo demo con `DEMO_DB_PATH` en `tmp_path`, servida con `werkzeug.serving.make_server` en `127.0.0.1` y un puerto libre, dentro de un hilo; se para al terminar. Reloj fijo a media tarde para que los datos sintéticos de Sevilla superen 30 °C (ver §7). |

**Cómo se impide el acceso a la red y a `instance/`:**
1. **Fixture `autouse` en `tests/conftest.py`** (lógica en `tests/network_guard.py`) que parchea `socket.socket.connect`, `connect_ex` y `socket.getaddrinfo` (por ahí pasan `create_connection`, `requests` y `urllib3`): cualquier conexión o resolución de nombre hacia un host distinto de `127.0.0.1`, `::1` o `localhost` lanza `NetworkBlockedError` **y queda anotada**; al terminar, la fixture hace fallar la prueba si hay algún intento anotado, aunque el código lo haya escondido con un `except`. Unitarias e integración no deberían abrir ninguna conexión; el e2e solo usa el servidor local.
2. **Ningún `OpenMeteoClient` con sesión real** en las pruebas: se usa `fake_provider` o `fake_session`.
3. **Navegador:** `context.route("**/*")` aborta toda petición que no vaya a `127.0.0.1` y la apunta en una lista; cada prueba e2e comprueba al final que la lista está vacía.
4. **BD:** todas las rutas de BD apuntan a `tmp_path`. Una fixture de sesión guarda el nombre, la fecha de modificación y el tamaño de los archivos de `instance/` al empezar y falla si algo cambia al terminar (archivos nuevos, borrados o modificados).
5. Pruebas de control (`tests/unit/test_bloqueo_red.py`): una IP externa, un nombre externo y `requests` a la API real quedan bloqueados, y `127.0.0.1` sigue permitido. Además, `tests/unit/test_fakes.py` comprueba los propios dobles.

---

## 5. Ambigüedades de los requisitos detectadas al diseñar las pruebas

No se modifica `01-definicion.md`. Para cada caso se deja escrita la interpretación elegida.

| # | Ambigüedad | Interpretación elegida (validada por el usuario en T-01b) |
|---|-----------|------------------------------------------------------------|
| A-1 | **RF-10 frente a RF-05.** RF-10 dice que, con la API inaccesible, *cada* ciudad con datos guardados muestra «Sin conexión, datos de HH:MM». Pero, según RF-05 y §5.3, dentro del TTL no se llama a la API, así que la app no sabe que está caída y devuelve `source: cache`. | RF-10 se prueba con la lectura **caducada** (más antigua que el TTL). Caso aparte: «API caída + caché vigente → dato de caché, `offline: false`, sin aviso», justificado por RF-05 y §5.3. |
| A-2 | **RF-02, «mismas coordenadas».** El requisito no dice con qué precisión se comparan. El controlador redondea a 4 decimales (≈ 11 m). | Se prueba como requisito aceptado: iguales al redondear a 4 decimales → 409; distintas en el 4.º decimal → 201. Origen: **decisión P-05 (no está en 01-definicion)**. |
| A-3 | **RF-01, longitud máxima de `q`.** RF-01 solo fija el mínimo (2). RNF-11 pide validar longitudes, sin cifra. | Se prueba como requisito aceptado: 100 caracteres → 200, 101 → 400. Origen: **decisión P-04 (no está en 01-definicion)**. |
| A-4 | **RF-01, `q` con solo espacios.** El requisito dice «vacío». | Una cadena de solo espacios se considera vacía → 400. |
| A-5 | **RF-01, «como máximo 10 resultados».** El límite lo aplica el proveedor, no el controlador. | Se comprueba en dos niveles: `OpenMeteoClient` corta a 10 si la API devuelve más (unitaria) y el servicio pide `limit=10` al proveedor (integración). |
| A-6 | **RF-04, código WMO desconocido.** El requisito no dice qué texto mostrar. | Solo se exige un texto no vacío, no una cadena concreta. |
| A-7 | **RF-13, ciudades de demo «con calor alto» y «viento fuerte».** No hay cifra y los datos tienen ciclo día/noche: Sevilla baja de 30 °C de noche. | Las pruebas que dependen de la alerta usan un reloj fijo a media tarde. Para Tarifa solo se exige que sea la ciudad con más viento del JSON. La búsqueda sin tildes ni mayúsculas es **decisión P-09 (no está en 01-definicion)**. |
| A-8 | **RF-12, «más de 7 días».** | Una lectura de exactamente 7 días **se conserva**; con 7 días y 1 s se borra. |

---

## 6. Matriz de trazabilidad

Tipos: **U** = unitaria, **I** = integración, **E** = interfaz (Playwright). Prioridad según §1. Si no se indica otro origen, el resultado esperado sale del criterio de aceptación del requisito en `01-definicion.md`.

### RF-01 · Búsqueda de ciudades (Alta)

| ID | Caso | Tipo | Resultado esperado |
|----|------|------|--------------------|
| RF01-01 | `GET /api/cities/search?q=Valencia` con un proveedor que devuelve 3 ciudades | I | 200; lista de 3 objetos con `name`, `admin1`, `country`, `latitude`, `longitude` y `timezone`. |
| RF01-02 | La API de geocoding simulada devuelve 12 resultados | U | `OpenMeteoClient.search_cities` devuelve 10; la petición lleva `count=10` y `language=es`. |
| RF01-03 | El servicio pide como máximo 10 resultados | I | El proveedor falso recibe `limit=10`. |
| RF01-04 | Sin coincidencias (geocoding sin clave `results`) | U, I | Lista vacía; la API responde 200 con `[]`. |
| RF01-05 | Resultado de geocoding sin latitud o sin nombre | U | No aparece en la lista (no se puede devolver una ciudad sin los campos exigidos). |
| RF01-06 | `q` ausente, `q=`, `q="   "` (A-4) y `q` de **1** carácter | I | 400 con `{"error": "<texto en español>"}`. |
| RF01-07 | `q` de **2** caracteres | I | 200. |
| RF01-08 | `q` de **100** caracteres | I | 200. Origen: decisión P-04 (no está en 01-definicion). |
| RF01-09 | `q` de **101** caracteres | I | 400 con error en español. Origen: decisión P-04 (no está en 01-definicion). |

### RF-11 · Búsqueda sin conexión (Media)

| ID | Caso | Tipo | Resultado esperado |
|----|------|------|--------------------|
| RF11-01 | El proveedor lanza `ConnectionError` | I | 503; el `error` contiene «No se puede buscar ahora: sin conexión con el servicio». |
| RF11-02 | Después del 503, el resto de la app | I | `/health`, `GET /api/cities` y `/api/dashboard` responden 200. |
| RF11-03 | App con `OpenMeteoClient` real y sesión falsa que responde **429** | I | Búsqueda → 503 (nunca 500). |

### RF-02 · Añadir favorita (Alta)

| ID | Caso | Tipo | Resultado esperado |
|----|------|------|--------------------|
| RF02-01 | `POST /api/cities` con una ciudad válida | I | 201 con `id`; la ciudad aparece en `GET /api/cities`. |
| RF02-02 | Repetir el POST con la misma ciudad | I | 409 con error en español; sigue habiendo 1 ciudad. |
| RF02-03 | Coordenadas que solo difieren en el 5.º decimal (iguales al redondear a 4) | I | 409, sin duplicar. Origen: decisión P-05 (no está en 01-definicion). |
| RF02-04 | Coordenadas que difieren en el 4.º decimal | I | 201; hay 2 ciudades. Origen: decisión P-05 (no está en 01-definicion). |
| RF02-05 | Cuerpos no válidos: no JSON, lista, sin `name`, sin `timezone`, latitud 91, longitud −181, latitud `"a"`, latitud `true` | I | 400 con error en español y ninguna fila nueva (RF-02 + RNF-11 + criterios de la iteración 3). |
| RF02-06 | Coordenadas en el límite: latitud ±90, longitud ±180 | I | 201. |
| RF02-07 | Repositorio: `add_city` dos veces con las mismas coordenadas | I | La segunda devuelve la ciudad existente con `creada = False`. |
| RF02-08 | Buscar «Sevilla» en la interfaz y pulsar «Añadir» | E | Aparece su tarjeta en el panel. |

### RF-03 · Eliminar favorita (Alta)

| ID | Caso | Tipo | Resultado esperado |
|----|------|------|--------------------|
| RF03-01 | `DELETE /api/cities/<id>` existente | I | 204; desaparece de `GET /api/cities` y de `/api/dashboard`. |
| RF03-02 | Borrado en cascada | I | Se borran sus lecturas y sus reglas específicas; las reglas globales y las lecturas de otras ciudades siguen. |
| RF03-03 | `DELETE` de un id inexistente, y repetir el borrado | I | 404 con `{"error": ...}`. |
| RF03-04 | Eliminar en la interfaz aceptando la confirmación (CU-02) | E | La tarjeta desaparece del panel. |

### RF-04 · Tiempo actual (Media)

| ID | Caso | Tipo | Resultado esperado |
|----|------|------|--------------------|
| RF04-01 | Elemento de `/api/dashboard` con lectura | I | `reading` tiene `temperature`, `apparent_temperature`, `humidity`, `wind_speed`, `weather_code` y `weather_text`. |
| RF04-02 | Traducción WMO: 0, 61 y 95; código desconocido (A-6) | U | «Despejado», «Lluvia ligera», «Tormenta»; texto no vacío para el desconocido. |
| RF04-03 | Tarjeta en la interfaz | E | Muestra los 5 datos con °C, % y km/h y el estado en español. |

### RF-05 · Refresco y caché (Alta) — incluye RNF-07

| ID | Caso | Tipo | Resultado esperado |
|----|------|------|--------------------|
| RF05-01 | Lectura obtenida en t0; panel en t0 + TTL − 1 s | I | `source: cache`; el proveedor no recibe ninguna llamada nueva. |
| RF05-02 | Panel en **t0 + TTL exacto** | I | `source: api`; 1 llamada nueva (el requisito dice «menos de TTL» → caché; con TTL exacto ya no es menos). |
| RF05-03 | Panel en t0 + TTL + 1 s | I | `source: api`. |
| RF05-04 | Dos `GET /api/dashboard` seguidos | I | Como mucho 1 llamada de forecast por ciudad (RNF-07); la segunda devuelve `source: cache`. |
| RF05-05 | La caché se mide con `fetched_at`, no con `observed_at` (§5.3) | I | Lectura con `observed_at` antiguo pero `fetched_at` reciente → `cache`. |
| RF05-06 | `METEOMONITOR_CACHE_TTL_SECONDS=60` | I | Con 59 s → `cache`; con 60 s → `api`. |
| RF05-07 | `/api/status` | I | `refresh_seconds` 300 por defecto y el valor configurado si se cambia. |
| RF05-08 | `GET /api/dashboard` sin favoritas (CU-03, flujo 2a) | I | 200 con `[]`; el proveedor no recibe ninguna llamada. |
| RF05-09 | Panel vacío en la interfaz (CU-03, flujo 2a) | E | Se muestra la invitación «No hay ciudades favoritas. Busca una ciudad y pulsa «Añadir»». |

### RF-06 · Persistencia de lecturas (Alta)

| ID | Caso | Tipo | Resultado esperado |
|----|------|------|--------------------|
| RF06-01 | Añadir una favorita (el proveedor da la lectura actual y 24 h) | I | La tabla `readings` tiene ≥ 20 lecturas de esa ciudad. |
| RF06-02 | Guardar dos veces la misma lectura (ciudad + instante) | I | 1 sola fila, con el `fetched_at` actualizado (§7). |
| RF06-03 | Llamada a la API desde el panel | I | La lectura nueva queda en `readings`. |
| RF06-04 | El proveedor falla al añadir (CU-01, 4b) | I | 201; la ciudad se guarda sin lecturas. |
| RF06-05 | Histórico de forecast simulado con horas futuras, horas de hace más de 24 h y valores nulos | U | Solo horas en [actual − 24 h, actual], ordenadas, sin nulos; la petición lleva `past_days=1`. |

### RF-07 · Histórico para la gráfica (Media)

| ID | Caso | Tipo | Resultado esperado |
|----|------|------|--------------------|
| RF07-01 | `GET /api/cities/<id>/history?hours=24` con lecturas de 30 h | I | Solo las de las últimas 24 h, ordenadas por hora, con `observed_at` en tiempo Unix. |
| RF07-02 | `hours` = 1 y 168 | I | 200 (rango 1–168 de §5.3). |
| RF07-03 | `hours` = 0, 169, −1 y `abc` | I | 400 con error en español. |
| RF07-04 | Ciudad inexistente | I | 404. |
| RF07-05 | Ciudad sin lecturas | I | 200 con `[]`. |
| RF07-06 | Seleccionar una tarjeta en la interfaz | E | Se dibuja la gráfica (lienzo visible). |

### RF-08 · Reglas de alerta (Alta)

| ID | Caso | Tipo | Resultado esperado |
|----|------|------|--------------------|
| RF08-01 | Crear reglas con las 4 métricas y los 4 operadores, global y de una ciudad | U, I | 201; aparecen en `GET /api/alerts`. |
| RF08-02 | Métrica `pressure`, operador `==`, umbral `"30"`, `true` o ausente, `city_id` `"1"` o inexistente | U, I | `ValueError` en el modelo; 400 con error en español en la API (§5.3: `city_id` inexistente → 400). |
| RF08-03 | `DELETE /api/alerts/<id>` existente / inexistente | I | 204 / 404. |

### RF-09 · Marcado de alertas (Alta)

| ID | Caso | Tipo | Resultado esperado |
|----|------|------|--------------------|
| RF09-01 | **Valor igual al umbral** (30 con umbral 30) | U | `>` no salta, `>=` salta, `<` no salta, `<=` salta. |
| RF09-02 | Valores por encima y por debajo con cada operador | U | Salta solo cuando se cumple la comparación. |
| RF09-03 | Cada métrica usa su propio valor | U | Una regla de humedad evalúa `humidity`, no `temperature` (las 4 métricas). |
| RF09-04 | Ámbito de la regla | U | Una regla global aplica a cualquier ciudad; una de ciudad solo a la suya. |
| RF09-05 | Texto de la regla | U | `temperature > 30` → «Temperatura > 30 °C». |
| RF09-06 | Panel con una regla global, una de la ciudad A y una de la ciudad B | I | `triggered_alerts` de A incluye la global y la de A, no la de B. |
| RF09-07 | Ciudad sin lectura (`source: none`) con reglas | I | `triggered_alerts` vacío, sin error. |
| RF09-08 | Crear `temperatura > 30` con Sevilla en demo; después borrarla | E | La tarjeta se marca y muestra «Temperatura > 30 °C»; al borrar la regla, la marca desaparece. |

### RF-10 · Resiliencia del panel (Alta) — incluye RNF-06

| ID | Caso | Tipo | Resultado esperado |
|----|------|------|--------------------|
| RF10-01 | Lectura **caducada** y proveedor que lanza `ConnectionError` | I | 200; `source: stored`, `offline: true` y `reading.observed_at` igual a la última lectura guardada. |
| RF10-02 | **Ciudad sin lecturas** y proveedor caído | I | 200; `source: none`, `offline: true`, `reading: null` y `error` en español. |
| RF10-03 | Panel con una ciudad con datos y otra sin datos, API caída | I | 200 con los dos elementos; nunca 500. |
| RF10-04 | **API caída + caché vigente** (A-1) | I | `source: cache`, `offline: false`, sin aviso. Justificación: RF-05 y §5.3. |
| RF10-05 | La API vuelve tras una caída (CU-06, paso 4) | I | En el siguiente refresco tras el TTL: `source: api`, `offline: false`. |
| RF10-06 | App con `OpenMeteoClient` y sesión falsa: HTTP 500, **429**, JSON roto, JSON que no es objeto, sin `current` | I | `/api/dashboard` 200 con `source: stored` (o `none`); nunca 500. |
| RF10-07 | Fallos de red simulados en el cliente: timeout, sin conexión, 500, **429**, JSON no válido, estructura inesperada | U | Todos se convierten en `ConnectionError` (RNF-06). |
| RF10-08 | El cliente usa el timeout configurado | U | Cada `get` lleva `timeout` igual al valor del constructor (RNF-06). |
| RF10-09 | `test_ui_aviso_sin_conexion_solo_interfaz`: `/api/dashboard` interceptado con una respuesta `offline` | E | La tarjeta muestra «Sin conexión, datos de HH:MM» con la hora local de la ciudad, y otra muestra «Sin datos disponibles». **Solo verifica cómo la interfaz muestra el aviso, no la resiliencia del servidor** (eso lo cubren RF10-01…06). |

### RF-12 · Retención (Media)

| ID | Caso | Tipo | Resultado esperado |
|----|------|------|--------------------|
| RF12-01 | Lectura de **exactamente 7 días** al consultar el panel (A-8) | I | Se conserva. |
| RF12-02 | Lectura de 7 días y 1 s | I | Se borra al consultar `/api/dashboard`. |
| RF12-03 | Purga tras guardar lecturas (alta de una favorita) | I | Las lecturas de más de 7 días de otras ciudades se borran. |
| RF12-04 | `METEOMONITOR_RETENTION_DAYS=2` | I | Una lectura de 3 días se borra; una de 1 día se conserva. |

### RF-13 · Modo demo (Media)

| ID | Caso | Tipo | Resultado esperado |
|----|------|------|--------------------|
| RF13-01 | Misma ciudad e instante, dos llamadas | U | Mismos valores (determinista, §8 iteración 6). |
| RF13-02 | `get_weather` de una ciudad del JSON | U | Lectura actual y 24 lecturas horarias ordenadas, ninguna posterior a la actual. |
| RF13-03 | Buscar «sevilla», «SEVILLA» y «Dubai» | U | Encuentra «Sevilla» y «Dubái». Origen de la parte de tildes y mayúsculas: decisión P-09 (no está en 01-definicion). |
| RF13-04 | Ciudades pensadas para alertas, a media tarde (A-7) | U | Sevilla y Dubái > 30 °C; Tarifa es la de más viento. |
| RF13-05 | `create_app` en modo demo con la red bloqueada | I | Búsqueda, alta y panel funcionan; la BD se crea en `DEMO_DB_PATH`, no en `DB_PATH`, y empieza sin favoritas ni reglas. |
| RF13-06 | Interfaz en modo demo | E | Se ve «MODO DEMO» y el navegador no hace ninguna petición fuera de `127.0.0.1`. |

### RNF comprobables

| ID | RNF | Caso | Tipo | Resultado esperado |
|----|-----|------|------|--------------------|
| RNF01-01 | RNF-01 (Media) | `Config.from_env({})` | U | Todos los valores por defecto de §5.4. |
| RNF01-02 | RNF-01 | Valores válidos cambiados | U | Se aplican. |
| RNF01-03 | RNF-01 | `REFRESH_SECONDS=abc`, fuera de rango, `DEMO=quizas`, URL `ftp://x` | U | `ValueError` con mensaje en español que nombra la variable. |
| RNF01-04 | RNF-01 | Ruta de BD relativa | U | Se resuelve respecto a la carpeta `app/`, no al directorio actual. |
| RNF01-05 | RNF-01 | `wsgi.main()` con una variable no válida | I | Devuelve 1 sin arrancar el servidor. |
| RNF04-01 | RNF-04 (Media) | `create_app` con una ruta de BD en un directorio que no existe | I | Crea el directorio y las tablas `cities`, `readings` y `alert_rules`; una segunda llamada no falla. |
| RNF09-01 | RNF-09 (Baja) | Carga de la página | E | Todas las peticiones van al mismo origen; Chart.js sale de `/static/vendor/`. |
| RNF11-01 | RNF-11 (Alta) | Ciudad con nombre `x'); DROP TABLE cities;--` | I | Se guarda literal y las tablas siguen intactas. |
| RNF11-03 | RNF-11 | `parametrize` sobre todas las rutas con entradas inválidas: `POST /api/cities` y `POST /api/alerts` (no JSON, lista, `null`, campos ausentes, tipos erróneos, textos de 121 caracteres, NaN e infinitos, valores fuera de rango), `GET /history?hours=` (`0`, `169`, `-1`, `abc`, vacío, `1.5`), `GET /search?q=` (vacío, 1 y 101 caracteres), ids inexistentes y ruta con id no numérico | I | Respuesta 4xx en todos los casos y **ninguna 5xx**. Las rutas que valida la app responden `{"error": ...}` en español; las de enrutado de Flask (id no numérico, método no permitido) solo se exige el 4xx. |
| RNF11-02 | RNF-11 | Ciudad con nombre `<b>x</b>` añadida por la API | E | La tarjeta muestra el texto literal, sin interpretar HTML. |
| RNF13-01 | RNF-13 (Baja) | Pie de página | E | «Datos meteorológicos: Open-Meteo.com» con enlace a `https://open-meteo.com/`. |
| E2E-CON | RNF-10, RF-13 | Durante cada flujo e2e | E | La consola del navegador no registra errores. |

---

## 7. Riesgos de las propias pruebas

- **Datos de demo dependientes de la hora:** el e2e de alertas usa un reloj fijo a media tarde (A-7); sin él fallaría de noche.
- **Refresco del navegador (RF-05, cliente):** no se espera 300 s reales. Si se prueba, será con el reloj de Playwright (`page.clock`), con prioridad Baja.

---

## 8. Criterio de salida

1. **Todas las pruebas en verde** (`unit`, `integration` y `e2e`), sin pruebas omitidas salvo las justificadas en este documento.
2. **Ninguna llamada de red** fuera de `127.0.0.1`: lo garantizan el bloqueo de sockets y el registro de peticiones del navegador, que sería una prueba en rojo.
3. **Cobertura de líneas ≥ 85 %** del paquete `meteomonitor` con unit + integración, y todos los casos de prioridad Alta de la matriz implementados. No se persigue el 100 %: quedan fuera, por ejemplo, el arranque de `wsgi.py` con servidor real y algunas ramas de log.
4. **Comprobación del oráculo (T-05):** los 3 errores inyectados (`>` tratado como `>=`, caché que ignora el TTL y API caída sin marcar `offline`) los detecta al menos una prueba cada uno.
5. La BD de `instance/` no cambia tras ejecutar la suite.
6. Cualquier diferencia entre el requisito y el código queda informada y decidida por el usuario, nunca ajustada en la prueba.

---

## 9. Plan de iteraciones

| Iteración | Prompt | Contenido | Cómo lo compruebas tú |
|-----------|--------|-----------|-----------------------|
| 1 | T-02 | Entorno: `requirements-dev.txt`, configuración de pytest con marcadores y cobertura, `scripts/setup_tests.sh` y `scripts/run_tests.sh`, `tests/conftest.py` y `tests/fakes.py` (fixtures de §4), bloqueo de red, guarda de `instance/`, prueba de humo `GET /health` y sección «Pruebas» en el README. | `./scripts/setup_tests.sh` termina bien; `pytest -m "not e2e"` pasa la prueba de humo; la prueba de control del bloqueo de red está en verde. |
| 2 | T-03 | Unitarias: RF04-02, RF08-01/02 (modelo), RF09-01…05, RNF01-01…04, `OpenMeteoClient` (RF01-02/04/05, RF06-05, RF10-07/08) y `DemoWeatherClient` (RF13-01…04). | `pytest -m unit` en verde; número de pruebas y cobertura de `models`, `config` y `providers`. |
| 3 | T-04 | Integración: repositorio, servicio y API (resto de casos I de RF-01…RF-12, RF13-05, RNF01-05, RNF04-01, RF05-08, RNF11-01 y RNF11-03). | `pytest -m integration` en verde, ninguna llamada de red y cobertura total con unit + integración. |
| 4 | T-05 | Ejecución completa con cobertura (log en `docs/evidencias/`), análisis de los fallos contra el requisito, revisión de líneas sin cubrir de prioridad Alta y comprobación del oráculo con 3 errores inyectados y revertidos. | Tabla «error inyectado → pruebas que lo detectan»; cobertura ≥ 85 %. |
| 5 | T-06 | e2e con Playwright en modo demo: RF02-08, RF05-09, RF03-04, RF04-03, RF07-06, RF09-08, RF10-09, RF13-06, RNF09-01, RNF11-02, RNF13-01 y la consola sin errores; captura al final de cada prueba. | `pytest -m e2e` en verde en *headless* y una vez con `--headed`; lista de peticiones externas vacía. |
| 6 | T-07 | Suite completa con cobertura, matriz actualizada con los nombres reales de las pruebas, estado final en este documento y README comprobado desde un clon limpio. Sin pruebas nuevas. | Log de la suite completa en verde y README seguido tal cual. |

Cada iteración va en su rama `feature/t-xx`, con commits que empiezan por el ID del prompt y un PR a `develop` que fusiona el usuario.

---

## 10. Estado final (T-06, 2026-12-14)

Resultado de ejecutar el plan. Todo lo anterior (§1 a §9) se conserva tal como se diseñó, con los cambios
de T-02 anotados arriba; este apartado recoge lo que se hizo y lo que no.

### 10.1 Pruebas por tipo

| Tipo | Pruebas | Por archivo |
|------|--------:|-------------|
| Unitarias | **324** | `test_bloqueo_red.py` (4), `test_config.py` (49), `test_demo.py` (63), `test_fakes.py` (5), `test_models.py` (138), `test_open_meteo.py` (65) |
| Integración | **285** | `test_api_alertas.py` (62), `test_api_ciudades.py` (49), `test_api_entradas_invalidas.py` (93), `test_api_panel.py` (25), `test_arranque.py` (5), `test_humo.py` (2), `test_repository.py` (21), `test_service.py` (28) |
| Interfaz (Playwright) | **13** | `test_interfaz.py` (13) |
| **Total** | **622** | todas en verde (`docs/evidencias/T-06_suite_completa.log`) |

Los 89 casos de la matriz (§6) tienen al menos una prueba; ninguna prueba cita un ID que no esté en la matriz.
Los casos que cambiaron respecto al diseño: se eliminó RNF08-01 (T-02), se añadieron RF05-08 y RF05-09 (T-02), RNF11-03
(T-01/T-02) y, solo en el e2e, «cancelar la confirmación» (CU-02 2a) y el flujo completo sin errores de consola (E2E-CON).
La prueba de RF10-09 se llama `test_rf10_09_ui_aviso_sin_conexion_solo_interfaz`.

### 10.2 Cobertura y criterio de salida

Cobertura de líneas del paquete `meteomonitor` con la suite completa: **99 %** (641 sentencias, 7 sin cubrir); objetivo del plan: ≥ 85 %.
Sin cubrir: `__init__.py` 21 (`_utc_now`, el reloj real) y 32-34 (el manejador de log), `config.py` 97 (`HOST` vacío),
`models.py` 99 (`Reading.value_of` con una métrica inválida) y `repository.py` 108 (un `raise` defensivo). Ninguna es de prioridad Alta.
Con `-m "not e2e"` la cobertura también era del 99 % y `controller.py` quedaba al 99 % (`index`); el e2e cubre esa línea.

| Criterio de §8 | Resultado |
|----------------|-----------|
| 1. Todas las pruebas en verde | Sí: 622 de 622 (`T-06_suite_completa.log`). |
| 2. Ninguna llamada de red | Sí: el bloqueo de sockets (T-02) y, en el e2e, el aborto de peticiones externas del navegador, con comprobación al terminar cada prueba. Se verificó con pruebas temporales que ambas guardas hacen fallar. |
| 3. Cobertura ≥ 85 % | Sí: 99 %. |
| 4. Oráculo (T-05) | Sí: los 3 errores inyectados los detecta al menos una prueba (ver §10.4). |
| 5. `instance/` sin cambios | Sí: hashes iguales antes y después, y la guarda de sesión lo vigila. |
| 6. Diferencias requisito/código informadas y decididas por el usuario | Sí: 3 defectos, ver §10.3. |

### 10.3 Defectos encontrados por las pruebas y corregidos

Las pruebas no se modificaron para que pasaran: se dejaron en rojo, el usuario decidió y se corrigió la aplicación.

| Iteración | Defecto | Requisito | Pruebas que lo detectaron | Corrección |
|-----------|---------|-----------|---------------------------|------------|
| T-03 → T-03b (`32aaf04`, PR #9) | Con `{"results": "texto"}` en geocoding, `search_cities` devolvía `[]` en lugar de `ConnectionError`. | RNF-06 | `test_rf10_07_una_busqueda_con_estructura_inesperada_es_connectionerror[results-es-un-texto]` | `open_meteo.py`: si `results` existe y no es una lista, lanza `ConnectionError`. |
| T-03 → T-03b (`32aaf04`, PR #9) | Un resultado con `"name": null` se devolvía con el nombre «None». | RF-01 | `test_rf01_05_un_resultado_sin_nombre_o_sin_coordenadas_no_aparece[nombre-nulo]` | `open_meteo.py`: se descartan los nombres nulos o vacíos. |
| T-04 → T-05 (`3f477b1`, PR #11) | Un id ≥ 2⁶³ lanzaba `OverflowError` de SQLite y daba un 500 en `DELETE /api/cities/<id>`, `GET /api/cities/<id>/history`, `DELETE /api/alerts/<id>` y en el `city_id` de `POST /api/alerts`. | RNF-11 | `test_rnf11_03_ninguna_entrada_invalida_da_un_error_5xx` (8 casos `*-id-enorme-*` y `regla-city_id-enorme-*`) | `controller.py`: se compara con 2⁶³ − 1 antes de consultar: 404 en las rutas con id y 400 en el `city_id`. |

Además, en T-04 se quitó un `except` inalcanzable de `search_cities` (`387b520`, PR #10), sin cambio de comportamiento.
Las evidencias de los fallos previos a la corrección están en `T-03_unit_con_fallos.log` y `T-04_integration_con_fallos.log`.

### 10.4 Comprobación del oráculo (T-05)

Cada error se introdujo temporalmente en la aplicación, se ejecutó `-m "not e2e"` (609 pruebas) y se revirtió; los errores no se confirmaron en ningún commit.

| Error inyectado | Pruebas en rojo | Ejemplos | Log |
|-----------------|----------------:|----------|-----|
| (a) `AlertRule` trata `>` como `>=` | 8 | `test_rf09_01_valor_igual_al_umbral`, `test_rf09_03_cada_metrica_evalua_su_propio_valor` | `T-05_oraculo_a.log` |
| (b) La caché ignora el TTL | 14 | `test_rf05_01_…`, `test_rf05_04_…` (servicio y API), `test_rf05_06_…`, `test_rf10_04_…` | `T-05_oraculo_b.log` |
| (c) Con la API caída no se marca `offline` | 10 | `test_rf10_01_…`, `test_rf10_02_…`, `test_rf10_06_…` (cliente real, 5 casos) | `T-05_oraculo_c.log` |

### 10.5 Limitaciones de las pruebas

1. **La igualdad con el umbral solo se cubre en las unitarias.** El error (a) lo detectan únicamente `test_rf09_01_*` y `test_rf09_03_*`
   (`tests/unit/test_models.py`); ninguna prueba de integración ni e2e usa una lectura exactamente igual al umbral. Una regresión de
   `>` frente a `>=` que se introdujera fuera de `AlertRule` (por ejemplo, en el servicio) pasaría inadvertida.
2. **El oráculo de RF-12 depende de la caché.** Con el error (b), 6 de las 14 pruebas en rojo (`test_rf12_01`, `_02` y `_04`, que cuentan
   todas las lecturas guardadas) fallan por un efecto secundario: al saltarse la caché, la llamada a la API añade 25 lecturas y la cuenta
   ya no coincide, aunque la purga sea correcta. Las pruebas de RF-12 no aíslan la retención de la caché.
3. **Solo Chromium** y, por defecto, en modo *headless*; no se prueban otros navegadores ni sistemas (solo macOS), ni la apariencia
   (colores, borde rojo de la alerta, diseño *responsive* de RNF-10): las capturas se guardan como evidencia, pero no se comparan.
4. **El refresco automático del navegador (RF-05, cliente)** no se prueba: no se espera el intervalo real ni se usa el reloj de Playwright.
5. **RF-13 (a), «desconectar el wifi»,** se sustituye por el bloqueo de sockets y el aborto de peticiones externas del navegador.
6. **RF10-09 solo verifica la interfaz:** `/api/dashboard` está interceptado, así que la resiliencia del servidor se prueba en integración (RF10-01 a RF10-06).
7. **Los datos del modo demo dependen de la hora:** el e2e usa un reloj fijo a las 15:00 UTC (A-7); Tarifa solo se prueba como «la ciudad con más viento».
8. **Los mensajes de error se comprueban como «en español»** con una lista de palabras frecuentes, no literalmente (salvo los que fija el requisito).
9. **Un solo oráculo de 3 errores:** no se hizo una prueba de mutación sistemática; el resultado solo garantiza esos 3 tipos de fallo.
10. **Fuera del alcance (§2):** la API real de Open-Meteo, gunicorn (RNF-02), RNF-03, RNF-05, RNF-08, RNF-12, RNF-14 y la concurrencia sobre SQLite.

### 10.6 Matriz de trazabilidad con los nombres reales de las pruebas

Cada fila es un caso de la matriz de §6; entre paréntesis (×n) el número de pruebas que genera `parametrize`.

| Caso | Pruebas |
|------|---------|
| RF01-01 | `test_api_ciudades.py::test_rf01_01_la_busqueda_devuelve_las_ciudades_con_los_campos_del_requisito` |
| RF01-02 | `test_open_meteo.py::test_rf01_02_cada_ciudad_trae_nombre_region_pais_latitud_longitud_y_zona_horaria`<br>`test_open_meteo.py::test_rf01_02_devuelve_como_maximo_10_resultados_aunque_la_api_envie_mas`<br>`test_open_meteo.py::test_rf01_02_la_peticion_pide_10_resultados_en_espanol` |
| RF01-03 | `test_api_ciudades.py::test_rf01_03_la_busqueda_pide_como_maximo_10_resultados_al_proveedor` |
| RF01-04 | `test_api_ciudades.py::test_rf01_04_sin_coincidencias_la_respuesta_es_200_con_lista_vacia`<br>`test_open_meteo.py::test_rf01_04_sin_coincidencias_devuelve_una_lista_vacia` ×2 |
| RF01-05 | `test_open_meteo.py::test_rf01_05_un_resultado_sin_nombre_o_sin_coordenadas_no_aparece` ×6 |
| RF01-06 | `test_api_ciudades.py::test_rf01_06_q_ausente_vacia_o_de_menos_de_2_caracteres_da_400` ×6 |
| RF01-07 | `test_api_ciudades.py::test_rf01_07_a_08_longitudes_validas_de_2_a_100_caracteres_dan_200` ×3 |
| RF01-08 | `test_api_ciudades.py::test_rf01_07_a_08_longitudes_validas_de_2_a_100_caracteres_dan_200` ×3 |
| RF01-09 | `test_api_ciudades.py::test_rf01_09_una_busqueda_de_101_caracteres_da_400` |
| RF11-01 | `test_api_ciudades.py::test_rf11_01_si_el_proveedor_no_responde_la_busqueda_da_503_con_el_texto_del_requisito` |
| RF11-02 | `test_api_ciudades.py::test_rf11_02_tras_un_503_el_resto_de_la_app_sigue_funcionando` |
| RF11-03 | `test_api_ciudades.py::test_rf11_03_con_el_cliente_real_y_una_sesion_falsa_la_busqueda_da_503_y_nunca_500` ×4 |
| RF02-01 | `test_api_ciudades.py::test_rf02_01_una_ciudad_anadida_aparece_en_la_lista_y_en_el_panel` |
| RF02-02 | `test_api_ciudades.py::test_rf02_02_repetir_la_misma_ciudad_da_409_y_no_se_duplica` |
| RF02-03 | `test_api_ciudades.py::test_rf02_03_coordenadas_iguales_al_redondear_a_4_decimales_dan_409` ×4 |
| RF02-04 | `test_api_ciudades.py::test_rf02_04_coordenadas_que_difieren_en_el_4_decimal_son_otra_ciudad` ×3 |
| RF02-05 | `test_api_ciudades.py::test_rf02_05_cuerpos_no_validos_dan_400_y_no_guardan_nada` ×8 |
| RF02-06 | `test_api_ciudades.py::test_rf02_06_coordenadas_en_el_limite_del_rango_son_validas` ×4 |
| RF02-07 | `test_repository.py::test_rf02_07_anadir_dos_veces_las_mismas_coordenadas_devuelve_la_existente`<br>`test_repository.py::test_rf02_07_coordenadas_distintas_son_otra_ciudad` ×3 |
| RF02-08 | `test_interfaz.py::test_rf02_08_buscar_sevilla_y_anadirla_muestra_su_tarjeta` |
| RF03-01 | `test_api_ciudades.py::test_rf03_01_eliminar_una_ciudad_da_204_y_desaparece_de_la_lista_y_del_panel` |
| RF03-02 | `test_api_ciudades.py::test_rf03_02_eliminar_una_ciudad_borra_sus_lecturas_y_sus_reglas_pero_no_las_globales`<br>`test_repository.py::test_rf03_02_borrar_una_ciudad_borra_sus_lecturas_y_sus_reglas_pero_no_lo_demas` |
| RF03-03 | `test_api_ciudades.py::test_rf03_03_eliminar_dos_veces_la_misma_ciudad_da_404_la_segunda`<br>`test_api_ciudades.py::test_rf03_03_eliminar_un_id_inexistente_da_404` ×3<br>`test_repository.py::test_rf03_03_borrar_una_ciudad_que_no_existe_devuelve_false` |
| RF03-04 | `test_interfaz.py::test_rf03_04_cancelar_la_confirmacion_no_borra_nada`<br>`test_interfaz.py::test_rf03_04_eliminar_aceptando_la_confirmacion_quita_la_tarjeta` |
| RF04-01 | `test_api_panel.py::test_rf04_01_el_panel_trae_los_5_datos_y_el_estado_del_cielo_en_espanol` |
| RF04-02 | `test_models.py::test_rf04_02_codigo_desconocido_da_un_texto_no_vacio` ×3<br>`test_models.py::test_rf04_02_todos_los_codigos_wmo_estan_traducidos` ×28<br>`test_models.py::test_rf04_02_traduce_el_codigo_wmo_a_texto_en_espanol` ×3 |
| RF04-03 | `test_interfaz.py::test_rf04_03_la_tarjeta_muestra_los_5_datos_con_sus_unidades_y_el_estado_en_espanol` |
| RF05-01 | `test_service.py::test_rf05_01_un_segundo_antes_del_ttl_se_sirve_la_cache_sin_llamar_a_la_api` |
| RF05-02 | `test_service.py::test_rf05_02_con_el_ttl_exacto_ya_se_llama_a_la_api` |
| RF05-03 | `test_service.py::test_rf05_03_un_segundo_despues_del_ttl_se_llama_a_la_api` |
| RF05-04 | `test_api_panel.py::test_rf05_04_dos_peticiones_seguidas_al_panel_hacen_una_sola_llamada_externa`<br>`test_service.py::test_rf05_04_dos_consultas_seguidas_hacen_como_mucho_una_llamada_por_ciudad` |
| RF05-05 | `test_service.py::test_rf05_05_la_cache_se_mide_con_fetched_at_y_no_con_observed_at` ×2 |
| RF05-06 | `test_service.py::test_rf05_06_con_cache_ttl_seconds_60_el_limite_esta_en_60_segundos` ×4 |
| RF05-07 | `test_api_panel.py::test_rf05_07_status_da_el_intervalo_configurado`<br>`test_api_panel.py::test_rf05_07_status_da_el_intervalo_de_refresco_por_defecto` |
| RF05-08 | `test_api_panel.py::test_rf05_08_el_panel_sin_favoritas_da_200_con_lista_vacia` |
| RF05-09 | `test_interfaz.py::test_rf05_09_el_panel_vacio_invita_a_buscar_una_ciudad` |
| RF06-01 | `test_api_ciudades.py::test_rf06_01_al_anadir_una_favorita_por_la_api_se_guardan_sus_ultimas_24_horas`<br>`test_repository.py::test_rf06_01_se_guardan_todas_las_lecturas_enviadas`<br>`test_service.py::test_rf06_01_al_anadir_una_favorita_se_cargan_sus_ultimas_24_horas`<br>`test_service.py::test_rf06_01_anadir_una_ciudad_que_ya_existe_no_vuelve_a_llamar_a_la_api` |
| RF06-02 | `test_repository.py::test_rf06_02_guardar_dos_veces_la_misma_lectura_no_la_duplica_y_actualiza_fetched_at` |
| RF06-03 | `test_service.py::test_rf06_03_la_lectura_obtenida_al_consultar_el_panel_queda_guardada` |
| RF06-04 | `test_api_ciudades.py::test_rf06_04_si_la_api_externa_falla_al_anadir_la_ciudad_se_guarda_igualmente`<br>`test_service.py::test_rf06_04_si_el_proveedor_falla_al_anadir_la_ciudad_se_guarda_sin_lecturas` |
| RF06-05 | `test_open_meteo.py::test_rf06_05_cada_hora_conserva_sus_propios_valores`<br>`test_open_meteo.py::test_rf06_05_el_historico_va_ordenado_de_mas_antiguo_a_mas_reciente`<br>`test_open_meteo.py::test_rf06_05_historico_solo_de_las_ultimas_24h_sin_prevision_futura`<br>`test_open_meteo.py::test_rf06_05_la_peticion_pide_actual_y_horas_de_ayer_y_hoy_en_unixtime_y_kmh`<br>`test_open_meteo.py::test_rf06_05_lectura_actual_con_los_5_datos`<br>`test_open_meteo.py::test_rf06_05_una_hora_con_un_valor_nulo_se_omite` ×5 |
| RF07-01 | `test_api_panel.py::test_rf07_01_el_historico_de_24_horas_va_ordenado_y_en_tiempo_unix`<br>`test_api_panel.py::test_rf07_01_sin_el_parametro_hours_se_usan_las_ultimas_24_horas`<br>`test_repository.py::test_rf07_01_el_historico_sale_ordenado_por_hora_y_solo_de_esa_ciudad` |
| RF07-02 | `test_api_panel.py::test_rf07_02_hours_1_y_168_son_validos` ×2 |
| RF07-03 | `test_api_panel.py::test_rf07_03_hours_fuera_de_rango_o_no_numerico_da_400` ×7 |
| RF07-04 | `test_api_panel.py::test_rf07_04_el_historico_de_una_ciudad_inexistente_da_404` |
| RF07-05 | `test_api_panel.py::test_rf07_05_una_ciudad_sin_lecturas_da_200_con_lista_vacia`<br>`test_repository.py::test_rf07_05_una_ciudad_sin_lecturas_da_una_lista_vacia` |
| RF07-06 | `test_interfaz.py::test_rf07_06_al_seleccionar_la_tarjeta_se_dibuja_la_grafica_de_24_horas` |
| RF08-01 | `test_api_alertas.py::test_rf08_01_se_crea_una_regla_con_cada_metrica_y_operador_y_aparece_en_la_lista` ×32<br>`test_api_alertas.py::test_rf08_01_una_regla_sin_city_id_es_global_y_la_lista_vacia_empieza_vacia`<br>`test_repository.py::test_rf08_01_las_reglas_se_guardan_con_id_y_se_listan_en_orden`<br>`test_models.py::test_rf08_01_acepta_las_4_metricas_y_los_4_operadores` ×32 |
| RF08-02 | `test_api_alertas.py::test_rf08_02_un_cuerpo_que_no_es_una_regla_da_400` ×4<br>`test_api_alertas.py::test_rf08_02_una_regla_a_la_que_le_falta_un_campo_obligatorio_da_400` ×3<br>`test_api_alertas.py::test_rf08_02_una_regla_con_algun_valor_no_valido_da_400_y_no_se_guarda` ×18<br>`test_models.py::test_rf08_02_rechaza_un_operador_no_permitido` ×8<br>`test_models.py::test_rf08_02_rechaza_una_metrica_no_permitida` ×6 |
| RF08-03 | `test_api_alertas.py::test_rf08_03_eliminar_dos_veces_la_misma_regla_da_404_la_segunda`<br>`test_api_alertas.py::test_rf08_03_eliminar_una_regla_existente_da_204_y_desaparece_de_la_lista`<br>`test_api_alertas.py::test_rf08_03_eliminar_una_regla_inexistente_da_404` ×2<br>`test_repository.py::test_rf08_03_borrar_una_regla_existente_y_una_inexistente` |
| RF09-01 | `test_models.py::test_rf09_01_valor_igual_al_umbral` ×16 |
| RF09-02 | `test_models.py::test_rf09_02_salta_solo_cuando_se_cumple_la_comparacion` ×19 |
| RF09-03 | `test_models.py::test_rf09_03_cada_metrica_evalua_su_propio_valor` ×4 |
| RF09-04 | `test_models.py::test_rf09_04_una_regla_global_aplica_a_todas_y_la_de_ciudad_solo_a_la_suya` ×8 |
| RF09-05 | `test_models.py::test_rf09_05_el_texto_incluye_el_nombre_y_la_unidad_de_la_metrica` ×4<br>`test_models.py::test_rf09_05_el_texto_muestra_el_operador_y_el_umbral` ×4<br>`test_models.py::test_rf09_05_texto_de_la_regla_del_ejemplo_del_requisito`<br>`test_models.py::test_rf09_05_umbrales_negativos_y_decimales_en_el_texto` ×2 |
| RF09-06 | `test_api_panel.py::test_rf09_06_las_alertas_cumplidas_salen_con_id_y_texto_en_el_panel`<br>`test_service.py::test_rf09_06_cada_ciudad_recibe_las_reglas_globales_y_las_suyas_pero_no_las_de_otra` |
| RF09-07 | `test_service.py::test_rf09_07_una_ciudad_sin_lectura_no_tiene_alertas_y_no_da_error` |
| RF09-08 | `test_interfaz.py::test_rf09_08_la_alerta_marca_la_tarjeta_y_al_borrar_la_regla_la_marca_desaparece` |
| RF10-01 | `test_repository.py::test_rf10_01_la_ultima_lectura_es_la_de_instante_mas_reciente_sin_importar_el_orden_de_guardado`<br>`test_service.py::test_rf10_01_con_la_api_caida_y_la_lectura_caducada_se_devuelve_la_ultima_guardada` |
| RF10-02 | `test_repository.py::test_rf10_02_sin_lecturas_no_hay_ultima_lectura`<br>`test_service.py::test_rf10_02_con_la_api_caida_y_sin_datos_guardados_no_hay_lectura` |
| RF10-03 | `test_api_panel.py::test_rf10_03_con_la_api_caida_el_panel_responde_200_con_datos_guardados_y_sin_datos`<br>`test_service.py::test_rf10_03_una_ciudad_con_datos_y_otra_sin_ellos_conviven_con_la_api_caida` |
| RF10-04 | `test_service.py::test_rf10_04_con_la_api_caida_pero_la_cache_vigente_no_hay_aviso_de_sin_conexion` |
| RF10-05 | `test_service.py::test_rf10_05_cuando_vuelve_la_api_el_aviso_desaparece_en_el_siguiente_refresco` |
| RF10-06 | `test_api_panel.py::test_rf10_06_con_el_cliente_real_y_respuestas_rotas_el_panel_da_200_y_nunca_500` ×5 |
| RF10-07 | `test_open_meteo.py::test_rf10_07_un_fallo_de_red_http_o_json_se_convierte_en_connectionerror` ×28<br>`test_open_meteo.py::test_rf10_07_una_busqueda_con_estructura_inesperada_es_connectionerror` ×2<br>`test_open_meteo.py::test_rf10_07_una_prevision_con_estructura_inesperada_es_connectionerror` ×11 |
| RF10-08 | `test_open_meteo.py::test_rf10_08_cada_peticion_lleva_el_timeout_del_cliente` ×3 |
| RF10-09 | `test_interfaz.py::test_rf10_09_ui_aviso_sin_conexion_solo_interfaz` |
| RF12-01 | `test_repository.py::test_rf12_01_una_lectura_de_exactamente_la_retencion_se_conserva`<br>`test_service.py::test_rf12_01_una_lectura_de_exactamente_7_dias_se_conserva_al_consultar_el_panel` |
| RF12-02 | `test_repository.py::test_rf12_02_una_lectura_de_7_dias_y_1_segundo_se_borra`<br>`test_service.py::test_rf12_02_una_lectura_de_7_dias_y_1_segundo_se_borra_al_consultar_el_panel` |
| RF12-03 | `test_repository.py::test_rf12_03_la_purga_afecta_a_todas_las_ciudades_y_cuenta_lo_borrado`<br>`test_service.py::test_rf12_03_al_guardar_lecturas_se_purgan_las_antiguas_de_otras_ciudades` |
| RF12-04 | `test_service.py::test_rf12_04_con_retention_days_2_solo_se_conservan_las_de_2_dias_o_menos` ×4 |
| RF13-01 | `test_demo.py::test_rf13_01_misma_ciudad_e_instante_dan_los_mismos_datos` ×10 |
| RF13-02 | `test_demo.py::test_rf13_02_devuelve_la_lectura_actual_y_24_lecturas_horarias_ordenadas` ×4<br>`test_demo.py::test_rf13_02_los_datos_sinteticos_son_fisicamente_plausibles` ×10 |
| RF13-03 | `test_demo.py::test_rf13_03_el_buscador_encuentra_cada_ciudad_del_json_por_su_nombre` ×10<br>`test_demo.py::test_rf13_03_la_busqueda_no_distingue_tildes_ni_mayusculas` ×9<br>`test_demo.py::test_rf13_03_la_busqueda_respeta_el_limite_de_resultados` ×3<br>`test_demo.py::test_rf13_03_sin_coincidencias_devuelve_una_lista_vacia` |
| RF13-04 | `test_demo.py::test_rf13_04_sevilla_y_dubai_superan_30_grados_a_media_tarde` ×8<br>`test_demo.py::test_rf13_04_tarifa_es_la_ciudad_con_mas_viento` ×8 |
| RF13-05 | `test_arranque.py::test_rf13_05_el_modo_demo_funciona_sin_red_y_con_su_propia_bd_vacia` |
| RF13-06 | `test_interfaz.py::test_rf13_06_el_distintivo_modo_demo_y_ninguna_peticion_fuera_de_127_0_0_1` |
| RNF01-01 | `test_config.py::test_rnf01_01_el_modo_normal_usa_la_bd_normal_y_el_demo_la_de_demo`<br>`test_config.py::test_rnf01_01_sin_variables_se_usan_los_valores_por_defecto` ×12 |
| RNF01-02 | `test_config.py::test_rnf01_02_los_parametros_se_leen_del_entorno_del_proceso`<br>`test_config.py::test_rnf01_02_un_valor_valido_se_aplica` ×14<br>`test_config.py::test_rnf01_02_una_ruta_absoluta_se_respeta` |
| RNF01-03 | `test_config.py::test_rnf01_03_un_valor_no_valido_detiene_el_arranque_con_un_mensaje_claro` ×18 |
| RNF01-04 | `test_config.py::test_rnf01_04_la_ruta_relativa_se_resuelve_respecto_a_la_carpeta_app`<br>`test_config.py::test_rnf01_04_las_rutas_por_defecto_no_dependen_del_directorio_de_trabajo` |
| RNF01-05 | `test_arranque.py::test_rnf01_05_host_puerto_y_debug_se_toman_del_entorno`<br>`test_arranque.py::test_rnf01_05_sin_mas_variables_que_la_ruta_de_la_bd_arranca_en_127_0_0_1_8000`<br>`test_arranque.py::test_rnf01_05_una_variable_no_valida_detiene_el_arranque_con_codigo_1_y_sin_servidor` |
| RNF04-01 | `test_arranque.py::test_rnf04_01_create_app_crea_el_directorio_y_las_tablas_y_se_puede_repetir`<br>`test_repository.py::test_rnf04_01_init_schema_crea_el_directorio_y_las_tres_tablas`<br>`test_repository.py::test_rnf04_01_init_schema_se_puede_repetir_sin_perder_datos` |
| RNF09-01 | `test_interfaz.py::test_rnf09_01_chart_js_sale_de_static_vendor_y_no_hay_ninguna_peticion_a_un_cdn` |
| RNF11-01 | `test_api_ciudades.py::test_rnf11_01_un_nombre_con_codigo_sql_se_guarda_literal_y_la_app_sigue_funcionando`<br>`test_repository.py::test_rnf11_01_un_nombre_con_codigo_sql_se_guarda_literal_y_las_tablas_siguen` |
| RNF11-03 | `test_api_entradas_invalidas.py::test_rnf11_03_ninguna_entrada_invalida_da_un_error_5xx` ×92<br>`test_api_entradas_invalidas.py::test_rnf11_03_tras_todas_las_entradas_invalidas_la_app_sigue_en_pie` |
| RNF11-02 | `test_interfaz.py::test_rnf11_02_un_nombre_con_html_se_muestra_como_texto_y_no_se_interpreta` |
| RNF13-01 | `test_interfaz.py::test_rnf13_01_el_pie_indica_la_atribucion_a_open_meteo_con_enlace` |
| E2E-CON | `test_interfaz.py::test_e2e_con_el_flujo_completo_no_registra_errores_en_la_consola` |
