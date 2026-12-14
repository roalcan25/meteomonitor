# MeteoMonitor — Plan de pruebas (Actividad 2)

> Documento previo a escribir las pruebas. Fecha: 2026-12-14.
> Fuente de verdad: [01-definicion.md](01-definicion.md) (RF, RNF, criterios de aceptación y casos de uso).
> El resultado esperado de cada caso sale del requisito; el código solo se usa para saber cómo invocar cada parte.
> Si una prueba falla porque el código no cumple el requisito, no se adapta la prueba: se informa y decide el usuario.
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
