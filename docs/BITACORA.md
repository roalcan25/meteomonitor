# Bitácora técnica — MeteoMonitor

Registro de cada petición durante el desarrollo asistido por IA. Una entrada por petición, solo con hechos.

---

### [P-01] Fase 0 — Definición y planificación: preguntas previas — 2026-12-14
- **Objetivo:** antes de diseñar, detectar ambigüedades del enunciado y proponer una opción por defecto para cada una.
- **Archivos creados/modificados:** ninguno. Se comprobó que `InteligenciaArtificial/Semestre2/Actividad1/` solo contenía `latex/` y que la carpeta `app/` no existía.
- **Decisiones tomadas y por qué:** se plantearon 5 preguntas, cada una con su propuesta por defecto:
  1. Cuándo se guardan las lecturas: *polling* del navegador cada 5 min, TTL de 10 min, carga inicial de 24 h y retención de 7 días.
  2. Cómo se definen las alertas: métrica, operador y umbral; regla global o por ciudad; solo marcado visual.
  3. Cómo funciona el modo demo: proveedor intercambiable, BD separada y sin red.
  4. Ajuste de clases: interfaz `WeatherProvider` y dataclass `Reading`.
  5. Interfaz, unidades e inyección de dependencias para facilitar las pruebas de la Actividad 2.
- **Problemas o errores encontrados:** ninguno.
- **Estado / pendiente:** a la espera de las respuestas del usuario.

---

### [P-02] Respuestas a las preguntas y generación de la definición — 2026-12-14
- **Objetivo:** con las respuestas y las restricciones del usuario, generar el documento de definición y esta bitácora sin escribir código de la aplicación.
- **Archivos creados/modificados:**
  - `app/docs/01-definicion.md` (creado).
  - `app/docs/BITACORA.md` (creado).
- **Decisiones tomadas y por qué:**
  - **Aceptadas por el usuario:**
    - Las propuestas 1, 2, 4 y 5 tal cual.
    - El modo demo, con prioridad **Media**, en la **última** iteración y sin activación automática cuando falla la API.
    - Clases cerradas: `WeatherProvider`, `OpenMeteoClient`, `DemoWeatherClient`, `WeatherService`, `ReadingRepository`, `City`, `Reading`, `AlertRule` y `DashboardController`.
    - No generar tests en esta fase.
  - **Restricciones del usuario incorporadas:**
    - Configuración por variables de entorno.
    - *Application factory* compatible con gunicorn.
    - Sin hilos ni schedulers en el servidor.
    - BD autocreada al arrancar.
    - Máximo 6 iteraciones, en el orden indicado.
  - **Tomadas por el asistente al redactar** (pendientes de que el usuario las valide):
    - El reloj se inyecta como función (`Callable[[], datetime]`) y no como clase, para no añadir clases.
    - Los fallos del proveedor se señalan con la excepción estándar `ConnectionError`, sin crear una excepción propia, por el mismo motivo.
    - `ReadingRepository` gestiona las tres tablas (`cities`, `readings`, `alert_rules`) como único acceso a SQLite.
    - `Config` es una dataclass de configuración, no una clase de dominio.
    - Los instantes se guardan en UTC como tiempo Unix (Open-Meteo con `timeformat=unixtime`). La conversión a la hora local de cada ciudad se hace en el navegador con `Intl.DateTimeFormat`, para no depender de la zona horaria del servidor (Render usa UTC).
    - La lectura actual y el histórico de 24 h se piden en una sola llamada de *forecast* (`current` + `hourly` + `past_days=1`).
    - Se añade el requisito RF-14 (prioridad Baja), `METEOMONITOR_DEMO_FAIL=1`, para enseñar la resiliencia en modo demo sin depender de la red.
    - Las URLs base de Open-Meteo son configurables (`METEOMONITOR_GEOCODING_URL`, `METEOMONITOR_FORECAST_URL`), para poder simular la caída de la API con curl en las iteraciones 2 y 4.
    - Restricciones `UNIQUE(latitude, longitude)` en `cities` y `UNIQUE(city_id, observed_at)` en `readings`, más `PRAGMA foreign_keys = ON` para que funcione el borrado en cascada.
    - Arranque en Render con 1 worker de gunicorn y varios hilos, por la concurrencia de escritura de SQLite.
    - Atribución a Open-Meteo en el pie de página (licencia CC BY 4.0).
  - **Limitaciones conocidas que se documentan:**
    - Con la app cerrada no se guardan lecturas.
    - En Render (plan gratuito) el disco es efímero y el servicio se suspende por inactividad, lo que provoca pérdida de la BD y huecos en el histórico.
    - Los datos "actuales" de Open-Meteo proceden de un modelo, no de una estación.
- **Problemas o errores encontrados:** ninguno. Los diagramas Mermaid no se han renderizado para verificarlos en este paso.
- **Estado / pendiente:** el usuario debe revisar `01-definicion.md`, en especial las decisiones tomadas por el asistente listadas arriba. La siguiente petición sería la iteración 1 (esqueleto y configuración).

---

### [P-03] Ajuste a entrega en local + Iteración 1 (esqueleto y configuración) — 2026-12-14
- **Objetivo:**
  - Reflejar en la definición que la app se presenta y evalúa en local y que Render es solo una propiedad del diseño y trabajo futuro.
  - Implementar la iteración 1.
- **Archivos creados/modificados:**
  - `docs/01-definicion.md` (modificado):
    - §1: entorno de entrega local y alcance.
    - RNF-01 reformulado: todas las variables tienen valor por defecto y la configuración no válida detiene el arranque.
    - RNF-02 reformulado como portabilidad.
    - Limitaciones: se quitan las de Render.
    - §5.1, §5.2 y §5.3: se quitan las referencias a Render.
    - §5.4: nuevas variables `METEOMONITOR_HOST`, `METEOMONITOR_PORT` y `METEOMONITOR_DEBUG`; se quita `PORT`.
    - Iteraciones 1 y 6 sin tareas de despliegue; el README tendrá como camino principal la ejecución local.
    - Nueva §9 "Trabajo futuro".
  - `meteomonitor/__init__.py` (creado): `create_app(config=None)`.
  - `meteomonitor/config.py` (creado): dataclass `Config` y funciones de lectura y validación del entorno.
  - `meteomonitor/controller.py` (creado): `DashboardController` con `/`, `/health` y `/api/status`.
  - `meteomonitor/templates/index.html` (creado, provisional).
  - `wsgi.py`, `requirements.txt` y `.gitignore` (creados).
  - Entorno virtual `.venv/` (creado, ignorado en git).
- **Decisiones tomadas y por qué:**
  - **Puerto local 8000 en lugar del 5000 de Flask.** En macOS el 5000 suele estar ocupado por AirPlay Receiver y daría un 403 en el equipo de quien evalúe. En este equipo el 5000 estaba libre en el momento de comprobarlo.
  - **Arranque principal con `python wsgi.py`.** Lee host, puerto y modo debug del entorno. Si `wsgi.py` se importa (p. ej. `gunicorn wsgi:app`), expone `app`.
  - **Rutas relativas de la BD** resueltas respecto a la carpeta `app/`, para que la app funcione igual se lance desde donde se lance.
  - **Configuración no válida** (no numérica, fuera de rango, booleano no reconocido, URL que no empieza por http/https) → `ValueError` con mensaje en español. `wsgi.py` lo muestra sin traza y sale con código 1.
  - **`DashboardController`** recibe de momento solo `Config`. El `WeatherService` se inyectará cuando exista (iteración 2).
  - **`app.json.ensure_ascii = False`**, para que las tildes salgan legibles en el JSON.
  - **Versiones fijadas en `requirements.txt`**: las instaladas en este momento (Flask 3.1.3, requests 2.34.2, gunicorn 27.0.1).
- **Problemas o errores encontrados:**
  - La primera versión de `config.py` usaba una clase auxiliar privada (`_EnvReader`). Eso contradecía el acuerdo de no añadir clases sin consultar, así que se sustituyó por funciones de módulo. Se repitieron las pruebas con el mismo resultado.
- **Verificación realizada (Python 3.15.2, macOS):**
  - Sin variables: `/health` → `{"status":"ok"}` 200; `/api/status` → `{"demo":false,"refresh_seconds":300}` 200; `/` muestra la página provisional con la atribución a Open-Meteo.
  - `METEOMONITOR_REFRESH_SECONDS=60 METEOMONITOR_DEMO=1` → `{"demo":true,"refresh_seconds":60}` y "MODO DEMO" en la página. En esta iteración solo es la marca: el modo demo real llega en la iteración 6.
  - `METEOMONITOR_REFRESH_SECONDS=abc`, `METEOMONITOR_DEMO=quizas` y `METEOMONITOR_FORECAST_URL=ftp://x` → mensaje de error claro y código de salida 1.
  - La ruta de la BD se resuelve a `app/instance/meteomonitor.db` aunque se lance desde otro directorio.
  - `gunicorn "meteomonitor:create_app()" --workers 1 --threads 4` arranca y `/health` responde 200.
  - La carpeta `instance/` todavía no se crea; la creación de la BD corresponde a la iteración 3.
- **Estado / pendiente:** iteración 1 completada a falta de que la revise el usuario. Siguiente: iteración 2 (cliente de Open-Meteo, modelos, `WeatherProvider` y `/api/cities/search`).

---

### [P-04] Iteración 2 — cliente de Open-Meteo, modelos y búsqueda de ciudades — 2026-12-14
- **Objetivo:**
  - Inicializar el repositorio git y hacer el commit del estado previo.
  - Implementar la iteración 2: modelos `City` y `Reading`, interfaz `WeatherProvider`, `OpenMeteoClient` y el endpoint `GET /api/cities/search`.
- **Archivos creados/modificados:**
  - Repositorio git en `app/` (rama `main`). Commit inicial `175c49b` "[P-01..P-03] Definición e iteración 1: esqueleto y configuración". No se modificó ninguna configuración de git; se usó la identidad que ya tenía el equipo.
  - `meteomonitor/models.py` (creado): `City`, `Reading`, tabla de códigos WMO → texto en español y lista de métricas.
  - `meteomonitor/providers/__init__.py` (creado, solo docstring).
  - `meteomonitor/providers/base.py` (creado): `WeatherProvider` (ABC) con `search_cities(query, limit=10)` y `get_weather(city)`.
  - `meteomonitor/providers/open_meteo.py` (creado): `OpenMeteoClient`.
  - `meteomonitor/controller.py` (modificado): constructor `DashboardController(config, provider)` y ruta `/api/cities/search`.
  - `meteomonitor/__init__.py` (modificado): `create_app(config=None, provider=None)` construye `OpenMeteoClient` con la configuración y se lo inyecta al controlador.
  - `docs/01-definicion.md` (modificado): RF-01 y CU-01 pasan a 10 resultados; diagrama de clases con `get_weather`; notas del servicio; iteración 2 reescrita con los criterios de esta petición.
- **Decisiones tomadas y por qué:**
  - **`get_weather(city)` devuelve una tupla `(lectura_actual, histórico_24h)`** con una sola llamada a *forecast*. Sustituye a `get_current` + `get_recent_hourly` del diseño anterior, por indicación del usuario. Se usó una tupla para no añadir una clase.
  - **Histórico de 24 h:** Open-Meteo devuelve ayer y hoy completos (48 horas, incluidas horas futuras). Se conservan solo las horas entre `actual − 24 h` y `actual`, ordenadas; las horas con algún valor nulo se omiten. No se usa reloj: la referencia es el instante de la lectura actual.
  - **Máximo 10 resultados de búsqueda** (el diseño decía 5), por indicación del usuario; la API recibe `count=10` y `language=es`.
  - **El controlador recibe el proveedor, no un servicio**, por indicación del usuario. `WeatherService` aparecerá en la iteración 3 y la búsqueda pasará por él.
  - **Todo fallo del proveedor → `ConnectionError`** con mensaje en español: timeout, conexión, HTTP 4xx/5xx, JSON no válido, JSON que no es un objeto y estructura inesperada. La causa original se conserva en la cadena de excepciones.
  - **Respuesta 503** de la búsqueda con `{"error": ...}` en español; el detalle técnico va al log del servidor como `WARNING`, sin traza.
  - **Validación de `q` (decidida por el asistente):** se recorta con `strip()`, mínimo 2 caracteres y máximo 100 (400 en ambos casos). El máximo de 100 no estaba en la petición.
  - **Resultados de geocoding incompletos** (sin nombre, latitud o longitud) se descartan. Si falta `country` se usa cadena vacía y si falta `timezone`, `"UTC"`.
  - **`id` excluido de la respuesta de búsqueda**, porque solo existe en ciudades guardadas.
  - **`User-Agent` genérico** (`MeteoMonitor/1.0`) en las peticiones.
  - **`AlertRule` no se crea todavía** (la petición pedía solo `City` y `Reading`); el diseño la situaba en `models.py` y pasa a la iteración 4.
- **Problemas o errores encontrados:**
  - El puerto 8000 estaba ocupado por un `wsgi.py` de la iteración 1 que el usuario había dejado en marcha. Mis primeras pruebas con curl dieron 404 en todo, porque respondía ese proceso con el código antiguo. No lo detuve. Las pruebas se repitieron en el puerto 8010 y, cuando el usuario lo liberó, en el 8000.
  - Revisando el código antes de probarlo: en la versión de `requests` instalada, el error de JSON inválido hereda también de `RequestException`, por lo que el `except` genérico lo habría atrapado con el mensaje equivocado. Se separó la lectura del JSON en un bloque propio.
  - Primera ejecución de las pruebas: los mensajes salían con "de el servicio" y las ciudades llevaban `"id": null`. Se corrigieron ambos.
  - Un cambio de redacción en `open_meteo.py` fue rechazado una vez en la herramienta; el usuario indicó que debía aplicarse, y se aplicó.
- **Verificación realizada** (Python 3.15.2, API real de Open-Meteo):
  - `/api/cities/search?q=Madrid` → 200 con 10 ciudades (España, Colombia, Filipinas…) con nombre, país, región, lat, lon y zona horaria.
  - Sin `q`, `q=` y `q=a` → 400 `{"error":"Escribe al menos 2 caracteres para buscar una ciudad."}`.
  - `q=xqzvkwjj` → 200 `[]`. `q=São Paulo` (con tildes y espacio) funciona. 150 caracteres → 400.
  - `METEOMONITOR_GEOCODING_URL=http://127.0.0.1:9/x` → 503 `{"error":"No se puede buscar ahora: sin conexión con el servicio de ciudades. ..."}`; `/health` sigue respondiendo 200 y el log no contiene ninguna traza.
  - `get_weather` contra la API real (script temporal, fuera del proyecto): lectura actual con sus 5 datos y 24 lecturas horarias ordenadas, todas anteriores a la lectura actual y dentro de 24 h.
  - Fallos simulados con una sesión falsa: timeout, sin conexión, HTTP 500 y 429, JSON inválido, JSON que no es objeto, `results` que no es lista, forecast sin `current` y con tipos inesperados → todos lanzan `ConnectionError`. Una respuesta sin `results` devuelve lista vacía.
  - No se generaron tests en el proyecto (acordado).
  - No verificado: un timeout real por red (solo simulado) y gunicorn en esta iteración. `get_weather` aún no tiene endpoint, así que solo se probó con el script.
- **Estado / pendiente:** iteración 2 completada a falta de que la revise el usuario con curl. Siguiente: iteración 3 (repositorio SQLite, `WeatherService` y favoritas).

---

### [P-05] Iteración 3 — repositorio SQLite y ciudades favoritas — 2026-12-14
- **Objetivo:** implementar la iteración 3: base de datos SQLite creada al arrancar, `WeatherService` y alta, listado y baja de ciudades favoritas con carga inicial de 24 h de histórico.
- **Archivos creados/modificados:**
  - `meteomonitor/repository.py` (creado): `ReadingRepository` con el esquema de las tres tablas, `init_schema`, `add_city`, `get_city`, `find_city_by_coords`, `list_cities`, `delete_city` y `save_readings`.
  - `meteomonitor/service.py` (creado): `WeatherService` con `search_cities`, `add_favorite`, `remove_favorite` y `list_favorites`.
  - `meteomonitor/controller.py` (modificado): el constructor recibe `WeatherService` en lugar del proveedor; rutas `GET/POST /api/cities` y `DELETE /api/cities/<id>`; validación del cuerpo del POST.
  - `meteomonitor/__init__.py` (modificado): `create_app(config, provider, repository, now)` compone repositorio, servicio y reloj; llama a `init_schema()` al arrancar.
  - `docs/01-definicion.md` (modificado): rutas `/api/favorites` → `/api/cities`, firmas reales de `add_city`, `save_readings` y `add_favorite`, índice redundante de `readings`, iteración 3.
- **Decisiones tomadas y por qué:**
  - **Rutas `/api/cities`** (y no `/api/favorites` como decía el diseño), según los criterios que dio el usuario.
  - **Una conexión SQLite por operación**, con `PRAGMA foreign_keys = ON`, para poder usarla desde varios hilos del servidor y para que el borrado en cascada funcione.
  - **Reloj inyectado:** `add_city` y `save_readings` reciben la hora (`created_at`, `fetched_at`) en vez de leerla ellos, de modo que el repositorio no depende del reloj del sistema.
  - **Duplicados:** `add_city` devuelve `(ciudad, creada)`; si las coordenadas ya existen, la restricción `UNIQUE` hace que devuelva la existente con `creada = False` y el controlador responde 409. Así no hace falta una excepción propia.
  - **Coordenadas redondeadas a 4 decimales** (unos 11 m) al recibirlas, para detectar duplicados aunque cambie la precisión. Open-Meteo da 5 decimales: Madrid pasa de `-3.70256` a `-3.7026` al guardarse.
  - **Alta tolerante a fallos:** si `get_weather` lanza `ConnectionError`, la ciudad se guarda igualmente (201), sin lecturas, y se registra un aviso en el log (CU-01, flujo 4b).
  - **Al dar de alta se guardan 25 lecturas:** 24 horarias más la actual.
  - **Validación del POST (decidida por el asistente):** `name` obligatorio; `country` y `admin1` opcionales; `latitude` entre -90 y 90 y `longitude` entre -180 y 180, numéricas (no booleanas ni NaN); `timezone` obligatorio, con caracteres permitidos y máximo 64; textos de máximo 120 caracteres. El cuerpo se lee como JSON aunque falte la cabecera `Content-Type`. La zona horaria no se comprueba contra la base de datos de zonas, para no depender de `tzdata` en otros sistemas.
  - **Tabla `alert_rules` creada ya**, aunque sus métodos y `AlertRule` llegan en la iteración 4, para no migrar el esquema después.
  - **No se implementan todavía** `get_latest_reading`, `get_readings_since`, `purge_readings_before` ni los métodos de reglas, porque esta iteración no los usa. La definición los situaba en esta iteración ("CRUD de las tres tablas").
  - **Sin índice adicional en `readings`:** el `UNIQUE (city_id, observed_at)` ya crea el índice. Se corrige la definición, que listaba uno aparte.
  - **El modo demo usa ya `demo.db`** (`config.active_db_path`), pero sigue usando `OpenMeteoClient`: el proveedor demo llega en la iteración 6.
- **Problemas o errores encontrados:**
  - Los criterios de aceptación no venían en el primer mensaje. Se dedujeron de la definición hasta que el usuario los envió, y con ellos cambiaron las rutas de `/api/favorites` a `/api/cities`.
  - Las rutas `/api/favorites` se habían escrito antes de recibirlos; se cambiaron antes de probar.
- **Verificación realizada** (Python 3.15.2, API real de Open-Meteo, BD en `instance/meteomonitor.db`):
  1. Con la BD borrada, al arrancar se crea `instance/meteomonitor.db` con `alert_rules`, `cities` y `readings`.
  2. `POST /api/cities` con Madrid → 201 con `"id":1`; `GET /api/cities` la lista.
  3. Repetir el POST → 409 `{"error":"Madrid, Comunidad Autónoma de Madrid, España ya está en favoritas."}`; `cities` sigue con 1 fila.
  4. Cuerpos inválidos → 400 con mensaje en español: `{"name":"X"}`, latitud 91, longitud 181, latitud `"a"`, `name` vacío, texto que no es JSON y `[1]`. Ninguno insertó filas.
  5. Tras reiniciar el servidor, Madrid sigue en `GET /api/cities`.
  6. Con Madrid y Valencia (25 lecturas cada una): `DELETE /api/cities/1` → 204 y solo quedan las lecturas de Valencia; repetirlo y `DELETE /api/cities/999` → 404 `{"error": ...}`.
  - Extra: con `METEOMONITOR_FORECAST_URL` apuntando a una URL muerta, el alta de Sevilla da 201, con 0 lecturas y el aviso en el log.
  - Los logs del servidor no contienen ninguna traza (`Traceback`).
  - Las pruebas dejaron BDs de prueba que se borraron al terminar: `instance/` no existe y no hay ningún servidor en marcha.
  - No verificado: carga concurrente, gunicorn en esta iteración y un directorio de BD sin permisos de escritura (en ese caso el arranque falla con el error de sqlite3 sin mensaje propio). No se generaron tests en el proyecto (acordado).
- **Estado / pendiente:** iteración 3 completada a falta de que la revise el usuario. Siguiente: iteración 4 (caché, resiliencia, alertas, retención, dashboard e histórico).

### [P-06] Ajuste de alcance del modo demo — 2026-12-14
- Objetivo: reducir el modo demo a una versión mínima, sin RF-14 ni precarga (el mensaje no traía ID; se numera P-06 por orden).
- Archivos creados/modificados: `docs/01-definicion.md` (RF-13, RF-14 eliminado, CU-07, variables, diagrama de clases, iteración 6, matriz); `meteomonitor/config.py` (se quita `demo_fail` y `METEOMONITOR_DEMO_FAIL`).
- Decisiones tomadas y por qué: `DemoWeatherClient.get_weather` devuelve lectura actual y 24 h sintéticas al añadir una ciudad; `demo.db` es solo otra ruta de BD, sin favoritas ni reglas sembradas (quedan fuera `default_favorites` y la precarga de 48 h). La iteración 6 empieza solo tras verificar el usuario la 5; si no cabe, el demo se descarta y se documenta como limitación. Se eliminó `demo_fail` de `config.py` porque quedaba sin uso. No se añadieron requisitos nuevos.
- Problemas o errores encontrados: un `grep` falló por la sintaxis de zsh y se repitió; sin más incidencias.
- Estado / pendiente: comprobado que `Config` y `create_app` importan bien; no se han ejecutado el servidor ni curl. Sin commit (no lo pediste). Pendiente: iteración 4.

### [P-07] Iteración 4 — WeatherService (caché y resiliencia) y alertas — 2026-12-14
- Objetivo: publicar P-06 con gitflow e implementar la iteración 4 (caché, resiliencia, purga, `AlertRule`, `/api/dashboard`, `/api/cities/<id>/history` y `/api/alerts`).
- Archivos: `models.py`, `repository.py`, `service.py`, `controller.py`, `__init__.py` (logging INFO) y `docs/01-definicion.md` (métodos de lecturas obligatorios aquí, carga de 24 h movida a esta iteración, API y diagrama).
- Decisiones: la caché mide `fetched_at` (la observación de Open-Meteo se redondea a 15 min) y `save_readings` pasa a actualizar en vez de ignorar; purga tras guardar y en cada `/api/dashboard`; regla con `city_id` inexistente → 400 (la definición decía 404); ciudad sin datos → 200 con `reading: null` y `error`; TTL y retención ya estaban en `config.py` desde la iteración 1.
- Git: `main` y `develop` publicados en P-05; P-06 en `feature/p-06-alcance-demo` fusionada en `develop` con `--no-ff`; P-07 en `feature/p-07-iteracion-4`, sin fusionar. No hay `gh`, así que no se abrieron PRs.
- Problemas: `git merge -F -` falló y la rama de P-07 nació sin P-06; se rehízo antes de escribir código. Mi entrada P-06 no traía ID en tu mensaje y se numeró por orden.
- Verificación (API real, curl y sqlite3): los 7 criterios, 400/404 de reglas e histórico, ciudad sin datos, caducidad real de la caché y cascada de reglas; sin trazas. No verificado: gunicorn, concurrencia y la caché con el TTL real de 10 min.

### [P-08] Iteración 5 — interfaz web — 2026-12-14
- Objetivo: página única en español (buscador, panel de tarjetas, gráfica de 24 h, alertas, refresco automático) en HTML, CSS y JS sin librerías, salvo Chart.js local.
- Archivos: `templates/index.html`, `static/css/app.css`, `static/js/app.js`, `static/vendor/chart.umd.min.js` (Chart.js 4.6.2, MIT), `controller.py` (`index` sin parámetros) y `docs/01-definicion.md`.
- Decisiones: Chart.js 4.6.2 y no la 4.6.3 (publicada hace 8 días); gráfica solo de 24 h, el selector de 48 h/7 d pasa a mejora futura (RF-07 y CU-04); icono `data:,` para que no haya un 404 de favicon en la consola; `refresh()` encola una segunda pasada si llega una acción durante un refresco; `confirm()` nativo al eliminar una ciudad (CU-02); el badge demo sale de `/api/status`.
- Git: el PR #1 de P-07 se fusionó en `main` y no en `develop`; `develop` se avanzó a `main` con fast-forward y P-08 parte de ahí.
- Problemas: la primera versión de `refresh()` descartaba las acciones hechas durante un refresco, y faltaba el icono; ambos se corrigieron antes de probar. jsdom 27 pidió `--experimental-require-module` con Node 22.11 (solo afecta a la prueba temporal).
- Verificación: sintaxis JS, assets servidos (200) y sin CDN; la página real ejecutada con jsdom contra el servidor (Chart.js real con canvas simulado) cubre los 7 criterios en 3 escenarios, todos PASS, sin errores de consola. No verificado en navegador real: aspecto y CSS (borde rojo, móvil), dibujo de la gráfica, `confirm()` y la consola de Chrome.

### [P-09] Iteración 6 — modo demo mínimo, README y gunicorn — 2026-12-14
- Objetivo: `DemoWeatherClient` con `METEOMONITOR_DEMO=1`, README con la ejecución local como camino principal y comprobar gunicorn.
- Archivos: `providers/demo.py`, `data/demo_cities.json` (10 ciudades), `__init__.py` (elige el proveedor según el modo), `README.md` (81 líneas) y `docs/01-definicion.md` (iteración 6 y nueva §10 «Estado final»).
- Decisiones: el ruido sale de `random.Random` sembrado con ciudad e instante (determinista); la hora solar se aproxima por la longitud para no depender de `tzdata`; Sevilla y Dubái con calor alto y Tarifa con viento fuerte; el buscador ignora tildes y mayúsculas; el log INFO del servicio sigue diciendo «Llamada a la API» también en demo, aunque no hay red.
- Git: `develop` ya contenía P-08 (PR #2) y se verificó antes de crear `feature/p-09-iteracion-6`. En `instance/` había una BD del usuario (`meteomonitor.db`): mis pruebas usaron otros puertos y BD temporales y no la tocaron.
- Problemas: ninguno de código. jsdom pidió `--experimental-require-module` (solo en la prueba temporal).
- Verificación: demo con `socket.connect` bloqueado (búsqueda, alta, alerta, 24 lecturas, solo `demo.db`); jsdom: demo con URLs de API muertas y regresión del modo normal (A, B, C), todo PASS sin errores de consola; `gunicorn "meteomonitor:create_app()" --workers 1 --threads 4` da 200 en `/`, `/api/dashboard` y `/static`; README seguido tal cual en una carpeta limpia exportada del índice.
- No verificado: wifi realmente apagado en un navegador, aspecto visual, Windows, y el clon desde GitHub (la rama no estaba publicada al probar).
