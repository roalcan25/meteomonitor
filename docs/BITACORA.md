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
