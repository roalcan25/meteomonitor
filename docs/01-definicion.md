# MeteoMonitor — Definición y planificación (Fase 0)

> Documento de diseño previo al desarrollo. Nombre provisional: **MeteoMonitor**.
> Fecha: 2026-12-14.

---

## 1. Descripción funcional

**Problema.** Quien sigue el tiempo de varias ciudades (las suyas, la de un viaje, la de su familia) tiene que consultar cada una por separado. No ve de un vistazo si alguna supera un umbral que le importa, como calor extremo o viento fuerte. Tampoco conserva un histórico propio de lo que ha pasado.

**Solución.** MeteoMonitor es una aplicación web de una sola página. Con ella el usuario:

- busca ciudades y las guarda como favoritas;
- ve en un panel el tiempo actual de todas ellas, que se refresca solo cada pocos minutos;
- consulta en una gráfica el histórico de temperatura que la app va guardando en local (SQLite);
- define alertas por umbral (por ejemplo, temperatura > 30 °C o viento > 50 km/h), que se marcan visualmente en el panel.

Los datos vienen de **Open-Meteo**, una API pública, gratuita y sin clave.

La app está pensada para **no romperse**:
- Si la API no responde, muestra los últimos datos guardados con el aviso "Sin conexión, datos de HH:MM".
- Tiene un **modo demo** que se activa con una variable de entorno. En ese modo funciona sin internet, con datos sintéticos, para poder enseñarla en cualquier situación.

**Usuario objetivo.** Una sola persona que ejecuta la aplicación en su propio equipo. No hay usuarios ni login.

**Entorno de entrega y evaluación.** La app se presenta y evalúa **en local**: `python wsgi.py` y el navegador en `http://127.0.0.1:8000`. Todas las variables de entorno tienen un valor por defecto, así que arranca sin configurar nada.

**Fuera de alcance:**
- usuarios y autenticación;
- notificaciones por correo o push;
- despliegue en la nube: no es un requisito de la entrega. El diseño lo hace posible (RNF-02) y queda como trabajo futuro (§9);
- pronóstico de horas futuras: los datos por horas de Open-Meteo solo se usan para rellenar el histórico pasado;
- histórico de alertas disparadas.

---

## 2. Requisitos funcionales

| ID | Requisito | Prioridad | Criterio de aceptación verificable |
|----|-----------|-----------|------------------------------------|
| RF-01 | Buscar una ciudad por nombre usando la API de geocoding. | Alta | `GET /api/cities/search?q=Valencia` devuelve como máximo 10 resultados (en español) con nombre, región, país, latitud, longitud y zona horaria; si no hay coincidencias, una lista vacía. Si `q` falta, está vacío o tiene menos de 2 caracteres, la respuesta es 400 con `{"error": ...}` en español. |
| RF-02 | Añadir una ciudad de los resultados a favoritas. | Alta | Tras `POST /api/cities`, la ciudad aparece en `GET /api/cities` y en el panel. Si se añade otra vez la misma ciudad (mismas coordenadas), la respuesta es 409 y no se duplica. |
| RF-03 | Eliminar una ciudad favorita. | Alta | Tras `DELETE /api/cities/<id>`, la ciudad desaparece del panel y se borran sus lecturas y sus reglas de alerta específicas. Si el id no existe, la respuesta es 404. |
| RF-04 | Mostrar el tiempo actual de cada favorita: temperatura, sensación térmica, humedad, viento y estado del cielo. | Alta | Cada tarjeta del panel muestra los 5 datos con sus unidades (°C, %, km/h) y el estado en texto en español, traducido del código WMO. |
| RF-05 | Refrescar el panel automáticamente. | Alta | El navegador vuelve a pedir `/api/dashboard` cada `METEOMONITOR_REFRESH_SECONDS` (300 s por defecto) sin recargar la página. El servidor no llama a la API externa para una ciudad si su última lectura tiene menos de `METEOMONITOR_CACHE_TTL_SECONDS` (600 s por defecto). Se comprueba con el campo `source` de la respuesta (`cache` o `api`). |
| RF-06 | Guardar en SQLite cada lectura obtenida de la API. | Alta | Cada lectura nueva queda en la tabla `readings`. Al añadir una favorita se cargan sus últimas 24 h por horas (`past_days=1`), así que justo después de añadirla tiene al menos 20 lecturas. |
| RF-07 | Mostrar una gráfica del histórico de temperatura de una ciudad. | Alta | Al seleccionar una favorita se dibuja con Chart.js la temperatura frente al tiempo, con lecturas leídas de SQLite. La gráfica muestra las últimas 24 h (el selector de 48 h y 7 días queda como mejora futura). El eje temporal usa la hora local de la ciudad. |
| RF-08 | Gestionar reglas de alerta: crear, listar y eliminar. | Alta | Una regla tiene métrica (`temperature`, `apparent_temperature`, `humidity`, `wind_speed`), operador (`>`, `>=`, `<`, `<=`), umbral numérico y, de forma opcional, una ciudad (si no tiene ciudad, es global). Si algún valor no es válido, la respuesta es 400. |
| RF-09 | Marcar visualmente las alertas activas en el panel. | Alta | Si la lectura mostrada de una ciudad cumple una regla aplicable (global o de esa ciudad), la tarjeta aparece resaltada y lista el texto de cada regla cumplida, p. ej. "Temperatura > 30 °C". |
| RF-10 | Resiliencia: si la API no responde, se muestran los últimos datos guardados. | Alta | Con la API inaccesible (sin red o con una URL base inválida), `/api/dashboard` responde 200 y cada ciudad con datos guardados se muestra con el aviso "Sin conexión, datos de HH:MM" (hora local de la ciudad). Las ciudades sin ningún dato muestran "Sin datos disponibles". No se produce ningún error 500. |
| RF-11 | Resiliencia en la búsqueda. | Media | Si la API de geocoding no responde, la búsqueda devuelve 503 y la interfaz muestra "No se puede buscar ahora: sin conexión con el servicio". El resto de la app sigue funcionando. |
| RF-12 | Retención del histórico. | Media | Tras guardar lecturas y en cada consulta de `/api/dashboard` se borran las que tienen más de `METEOMONITOR_RETENTION_DAYS` días (7 por defecto). |
| RF-13 | Modo demo activable por variable de entorno. | Media | Con `METEOMONITOR_DEMO=1`: (a) no se hace ninguna petición de red, lo que se comprueba en la pestaña Red de DevTools y desconectando el wifi; (b) el buscador encuentra las ciudades del JSON local; (c) se usa `demo.db`, que es solo otra ruta de BD (empieza vacía, sin favoritas ni reglas precargadas), y al añadir una ciudad se guardan su lectura actual y 24 h de histórico sintético, con el mismo flujo que en modo normal; (d) la cabecera muestra "MODO DEMO". |

---

## 3. Requisitos no funcionales

| ID | Requisito | Criterio |
|----|-----------|----------|
| RNF-01 | **Configuración por variables de entorno, con valores por defecto.** | Todos los parámetros (ruta de la BD, intervalo de refresco, TTL de caché, retención, timeout HTTP, URLs base de la API, modo demo, host y puerto locales) se leen del entorno y **todos** tienen valor por defecto. En local, `python wsgi.py` arranca sin definir ninguna variable. Las rutas relativas se resuelven respecto a la carpeta `app/`, no al directorio desde el que se lanza. Un valor no válido (p. ej. `METEOMONITOR_REFRESH_SECONDS=abc`) detiene el arranque con un mensaje claro. Ver §5.4. |
| RNF-02 | **Portabilidad (propiedad del diseño, no requisito de entrega).** | La app podría desplegarse en un PaaS como Render sin reescribir código: *application factory* `create_app()` compatible con un servidor WSGI (gunicorn), configuración solo por entorno y ningún proceso en segundo plano. Se comprueba en local arrancando también con `gunicorn "meteomonitor:create_app()"`. El despliegue real es trabajo futuro (§9). |
| RNF-03 | **Sin procesos en segundo plano en el servidor.** | No hay hilos, schedulers ni tareas periódicas. Todo el refresco lo dispara el navegador mediante *polling*. |
| RNF-04 | **La BD se crea sola.** | Al arrancar, `create_app()` ejecuta el esquema con `CREATE TABLE IF NOT EXISTS` y crea el directorio de la BD si no existe. |
| RNF-05 | **Diseño testeable.** | Dependencias inyectadas por constructor: proveedor (`WeatherProvider`), repositorio (`ReadingRepository`) y reloj (`now: Callable[[], datetime]`). Ninguna clase de negocio crea sus dependencias ni llama directamente a `datetime.now()`. En esta fase no se generan tests. |
| RNF-06 | **Robustez frente a la API externa.** | Las peticiones HTTP tienen un timeout (5 s por defecto). Cualquier fallo de red, HTTP o de formato se convierte en `ConnectionError` dentro del proveedor y el servicio lo gestiona. Ningún fallo externo provoca un 500. |
| RNF-07 | **Uso responsable de la API.** | Como mucho una llamada de *forecast* por ciudad cada `CACHE_TTL` (600 s). Con 10 favoritas son unas 1 440 llamadas al día, por debajo del límite de uso no comercial de Open-Meteo (10 000/día). |
| RNF-08 | **Rendimiento.** | Si todas las lecturas están en caché, `/api/dashboard` responde en menos de 500 ms con 10 favoritas en local. |
| RNF-09 | **Frontend sin dependencias externas en tiempo de ejecución.** | Chart.js se sirve desde `static/vendor/` y no se usa ningún CDN. HTML, CSS y JS van sin frameworks. |
| RNF-10 | **Usabilidad.** | Interfaz en español, en una sola página, legible en móvil (diseño *responsive* básico). Unidades: °C, %, km/h. Horas en la zona horaria de cada ciudad. |
| RNF-11 | **Seguridad básica.** | Se validan todas las entradas de la API JSON (longitudes, listas permitidas, rangos numéricos). Todas las consultas SQL son parametrizadas. En el frontend los datos se insertan con `textContent` (sin `innerHTML` con datos externos). No hay secretos, porque Open-Meteo no usa clave. |
| RNF-12 | **Dependencias mínimas.** | Python ≥ 3.10. `requirements.txt` solo con `Flask`, `requests` y `gunicorn`. |
| RNF-13 | **Atribución de datos.** | El pie de página indica "Datos meteorológicos: Open-Meteo.com" con enlace, como exige su licencia CC BY 4.0. |
| RNF-14 | **Mantenibilidad.** | Arquitectura por capas (§5). El controlador no contiene lógica de negocio ni SQL. El código sigue PEP 8. |

### Limitaciones conocidas (aceptadas)

1. **Con la app cerrada no se guardan lecturas.** No hay proceso en segundo plano (RNF-03), así que el histórico tiene huecos en los periodos en que nadie tiene el panel abierto. Al añadir una ciudad solo se rellenan sus 24 h previas.
2. **SQLite y concurrencia:** está pensado para un solo usuario y un solo proceso. Si se sirviera con gunicorn, sería con un único worker (y varios hilos) para evitar contención de escritura entre procesos.
3. Los datos "actuales" de Open-Meteo vienen de un modelo meteorológico, no de una estación, y tienen una resolución de unos 15 minutos.

---

## 4. Casos de uso principales

**Actor único:** Usuario. **Actor secundario:** API Open-Meteo.

| ID | Caso de uso | Flujo principal | Flujos alternativos | RF |
|----|-------------|-----------------|---------------------|----|
| CU-01 | Buscar y añadir una ciudad favorita | 1. El usuario escribe un nombre. 2. El sistema muestra hasta 10 coincidencias. 3. El usuario pulsa "Añadir" en una. 4. El sistema la guarda, carga sus últimas 24 h y la muestra en el panel. | 2a. No hay resultados: se muestra "Sin resultados". 2b. La API no responde: aviso de sin conexión. 4a. Ya era favorita: aviso "Ya está en favoritas". 4b. Falla la carga de las 24 h: la ciudad se guarda igualmente y el histórico se irá llenando. | RF-01, RF-02, RF-06, RF-11 |
| CU-02 | Eliminar una ciudad favorita | 1. El usuario pulsa "Eliminar" en una tarjeta. 2. El sistema pide confirmación. 3. Borra la ciudad, sus lecturas y sus reglas específicas. | 2a. El usuario cancela y no se borra nada. | RF-03 |
| CU-03 | Consultar el panel | 1. El usuario abre la app. 2. El sistema muestra una tarjeta por favorita con el tiempo actual y las alertas activas. 3. Cada *N* minutos el navegador vuelve a pedir los datos y actualiza las tarjetas. | 2a. No hay favoritas: se muestra una invitación a buscar una ciudad. | RF-04, RF-05, RF-09 |
| CU-04 | Ver el histórico de temperatura | 1. El usuario selecciona una ciudad. 2. El sistema dibuja la gráfica de las últimas 24 h. 3. (Mejora futura) El usuario puede cambiar a 48 h o 7 días. | 2a. Hay menos de 2 lecturas: se muestra "Histórico insuficiente". | RF-07 |
| CU-05 | Gestionar alertas | 1. El usuario elige métrica, operador, umbral y, si quiere, una ciudad. 2. El sistema valida y guarda la regla. 3. Las tarjetas afectadas se marcan en el siguiente refresco (o al momento). 4. El usuario puede eliminar reglas de la lista. | 2a. Hay datos no válidos: se muestra un mensaje de error y no se guarda. | RF-08, RF-09 |
| CU-06 | Consultar sin conexión | 1. Durante un refresco la API no responde. 2. El sistema devuelve la última lectura guardada de cada ciudad. 3. La tarjeta muestra "Sin conexión, datos de HH:MM". 4. Cuando vuelve la conexión, el aviso desaparece en el siguiente refresco. | 2a. Una ciudad no tiene datos guardados: se muestra "Sin datos disponibles". | RF-10 |
| CU-07 | Presentar la app en modo demo | 1. Se arranca con `METEOMONITOR_DEMO=1`. 2. El sistema crea `demo.db` vacía. 3. El usuario busca una ciudad del JSON local y la añade; el sistema guarda su lectura actual y 24 h de histórico sintético. 4. La app funciona igual que en modo normal, con el distintivo "MODO DEMO" y sin red. | — | RF-13 |

---

## 5. Arquitectura

### 5.1 Capas

```
┌─────────────────────────────────────────────────────────────┐
│ Presentación (navegador)                                    │
│   index.html + app.js + app.css + Chart.js (local)          │
│   Polling cada REFRESH_SECONDS → API JSON                   │
└──────────────────────────────┬──────────────────────────────┘
                               │ HTTP/JSON
┌──────────────────────────────▼──────────────────────────────┐
│ Controlador (Flask)                                          │
│   DashboardController: rutas, validación de entrada,        │
│   serialización JSON y códigos HTTP. Sin lógica de negocio. │
└──────────────────────────────┬──────────────────────────────┘
┌──────────────────────────────▼──────────────────────────────┐
│ Servicio (negocio)                                          │
│   WeatherService: favoritas, caché por TTL, resiliencia,    │
│   evaluación de alertas, retención. Recibe por constructor: │
│   provider, repository, now.                                │
└───────────────┬────────────────────────────┬────────────────┘
┌───────────────▼──────────────┐ ┌───────────▼────────────────┐
│ Proveedores (datos externos) │ │ Persistencia               │
│  WeatherProvider (interfaz)  │ │  ReadingRepository         │
│   ├ OpenMeteoClient (HTTP)   │ │  (sqlite3, SQL a mano)     │
│   └ DemoWeatherClient (local)│ │                            │
└──────────────────────────────┘ └────────────────────────────┘
        Modelos compartidos: City, Reading, AlertRule (dataclasses)
```

**Composición.** `create_app()` lee la configuración y crea el repositorio, el proveedor (`OpenMeteoClient` o `DemoWeatherClient` según `METEOMONITOR_DEMO`) y el servicio. Después registra el controlador. Es el único sitio donde se decide qué implementación se usa.

**Decisiones de diseño:**
- **Reloj.** Se inyecta como función (`now: Callable[[], datetime]`, por defecto `lambda: datetime.now(timezone.utc)`) y no como clase, para no añadir clases.
- **Errores del proveedor.** Se usa la excepción estándar `ConnectionError` en lugar de una excepción propia, por el mismo motivo.
- **`ReadingRepository`** gestiona las tres tablas (ciudades, lecturas y reglas). Es una única puerta de acceso a SQLite, otra vez para respetar el número de clases acordado.
- **Instantes de tiempo.** Se guardan en **UTC como tiempo Unix (INTEGER)**; Open-Meteo los entrega así con `timeformat=unixtime`. La conversión a la hora local de cada ciudad se hace en el navegador con `Intl.DateTimeFormat` y el campo `timezone` de la ciudad. Así el resultado no depende de la zona horaria del equipo donde corre el servidor.

### 5.2 Estructura de carpetas

```
app/
├── meteomonitor/                 # Paquete de la aplicación
│   ├── __init__.py               # create_app() — application factory y composición
│   ├── config.py                 # Lectura de variables de entorno → objeto Config
│   ├── models.py                 # City, Reading, AlertRule (+ tabla de códigos WMO → texto)
│   ├── providers/
│   │   ├── __init__.py
│   │   ├── base.py               # WeatherProvider (ABC)
│   │   ├── open_meteo.py         # OpenMeteoClient
│   │   └── demo.py               # DemoWeatherClient
│   ├── repository.py             # ReadingRepository + esquema SQL
│   ├── service.py                # WeatherService
│   ├── controller.py             # DashboardController (Blueprint + rutas)
│   ├── data/
│   │   └── demo_cities.json      # Ciudades del modo demo
│   ├── templates/
│   │   └── index.html
│   └── static/
│       ├── css/app.css
│       ├── js/app.js
│       └── vendor/chart.umd.min.js
├── instance/                     # BD SQLite (se crea sola; ignorada en git)
├── docs/
│   ├── 01-definicion.md
│   └── BITACORA.md
├── wsgi.py                       # app = create_app(); `python wsgi.py` arranca en local
├── requirements.txt
├── .gitignore
└── README.md
```

### 5.3 API JSON (contrato entre frontend y backend)

| Método | Ruta | Descripción | Respuestas |
|--------|------|-------------|------------|
| GET | `/` | Página única | 200 HTML |
| GET | `/health` | Comprobación de vida | 200 `{"status":"ok"}` |
| GET | `/api/status` | Configuración visible: `demo`, `refresh_seconds` | 200 |
| GET | `/api/cities/search?q=` | Buscar ciudades (RF-01) | 200, 400, 503 |
| GET | `/api/cities` | Listar favoritas | 200 |
| POST | `/api/cities` | Añadir favorita (cuerpo: datos de la ciudad del resultado de búsqueda) | 201, 400, 409 |
| DELETE | `/api/cities/<id>` | Eliminar favorita | 204, 404 |
| GET | `/api/dashboard` | Estado actual de todas las favoritas con alertas | 200 |
| GET | `/api/cities/<id>/history?hours=24` | Lecturas para la gráfica (1–168 h) | 200, 400, 404 |
| GET | `/api/alerts` | Listar reglas | 200 |
| POST | `/api/alerts` | Crear regla (un `city_id` inexistente es un dato inválido) | 201, 400 |
| DELETE | `/api/alerts/<id>` | Eliminar regla | 204, 404 |

Ejemplo del elemento de `/api/dashboard` para una ciudad:

```json
{
  "city": {"id": 1, "name": "Sevilla", "admin1": "Andalucía", "country": "España", "timezone": "Europe/Madrid"},
  "reading": {"observed_at": 1797256800, "temperature": 31.4, "apparent_temperature": 32.0,
              "humidity": 28, "wind_speed": 12.6, "weather_code": 0, "weather_text": "Despejado"},
  "source": "api",
  "offline": false,
  "triggered_alerts": [{"id": 3, "text": "Temperatura > 30 °C"}]
}
```

Valores de `source`:
- `api`: lectura recién obtenida;
- `cache`: lectura guardada con menos de TTL de antigüedad;
- `stored`: lectura guardada que se usa porque la API ha fallado (en ese caso `offline: true`; la hora de la lectura es `reading.observed_at`);
- `none`: la API ha fallado y no hay nada guardado (`offline: true`, `reading: null` y un campo `error` en español).

`observed_at` va en tiempo Unix (UTC). La caché se mide con el momento en que se obtuvo la lectura (`fetched_at` en BD), no con su `observed_at`, porque Open-Meteo redondea la observación a intervalos de 15 minutos.

### 5.4 Variables de entorno

| Variable | Por defecto | Uso |
|----------|-------------|-----|
| `METEOMONITOR_DB_PATH` | `instance/meteomonitor.db` | Ruta de la BD en modo normal |
| `METEOMONITOR_DEMO` | `0` | `1` activa el modo demo |
| `METEOMONITOR_DEMO_DB_PATH` | `instance/demo.db` | Ruta de la BD en modo demo (solo otra ruta, separada de la normal) |
| `METEOMONITOR_REFRESH_SECONDS` | `300` | Intervalo de *polling* del navegador |
| `METEOMONITOR_CACHE_TTL_SECONDS` | `600` | Antigüedad máxima de una lectura antes de volver a llamar a la API |
| `METEOMONITOR_RETENTION_DAYS` | `7` | Días de histórico que se conservan |
| `METEOMONITOR_HTTP_TIMEOUT` | `5` | Timeout (s) de las peticiones a Open-Meteo |
| `METEOMONITOR_GEOCODING_URL` | `https://geocoding-api.open-meteo.com/v1/search` | URL base de geocoding (configurable para simular fallos) |
| `METEOMONITOR_FORECAST_URL` | `https://api.open-meteo.com/v1/forecast` | URL base de forecast |
| `METEOMONITOR_HOST` | `127.0.0.1` | Interfaz donde escucha `python wsgi.py` |
| `METEOMONITOR_PORT` | `8000` | Puerto de `python wsgi.py`. No es 5000 porque en macOS ese puerto suele estar ocupado por AirPlay Receiver. |
| `METEOMONITOR_DEBUG` | `0` | `1` activa el modo debug de Flask (recarga automática) en local |

Ninguna variable es obligatoria: sin definir nada, la app arranca en modo normal en `http://127.0.0.1:8000` con la BD en `app/instance/meteomonitor.db`.

### 5.5 Uso de Open-Meteo

- **Geocoding:** `GET {GEOCODING_URL}?name=<q>&count=10&language=es&format=json`. Se usan los campos `name`, `admin1`, `country`, `latitude`, `longitude` y `timezone`.
- **Forecast** (tiempo actual y últimas 24 h en una sola llamada): `GET {FORECAST_URL}?latitude=..&longitude=..&current=temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code&hourly=<mismas variables>&past_days=1&forecast_days=1&timeformat=unixtime&wind_speed_unit=kmh`.

---

## 6. Diagrama de clases

```mermaid
classDiagram
    direction LR

    class City {
        <<dataclass>>
        +id: int | None
        +name: str
        +admin1: str | None
        +country: str
        +latitude: float
        +longitude: float
        +timezone: str
        +display_name() str
    }

    class Reading {
        <<dataclass>>
        +city_id: int | None
        +observed_at: datetime
        +temperature: float
        +apparent_temperature: float
        +humidity: float
        +wind_speed: float
        +weather_code: int
        +source: str
        +fetched_at: datetime | None
        +value_of(metric: str) float
        +weather_text() str
    }

    class AlertRule {
        <<dataclass>>
        +id: int | None
        +metric: str
        +operator: str
        +threshold: float
        +city_id: int | None
        +__post_init__() valida metric y operator
        +applies_to(city_id: int) bool
        +is_triggered(reading: Reading) bool
        +describe() str
    }

    class WeatherProvider {
        <<abstract>>
        +search_cities(query: str, limit: int = 10) list~City~
        +get_weather(city: City) tuple~Reading, list~Reading~~
    }

    class OpenMeteoClient {
        -geocoding_url: str
        -forecast_url: str
        -timeout: float
        -session: requests.Session
        +search_cities(query, limit) list~City~
        +get_weather(city) tuple~Reading, list~Reading~~
        -_get_json(url, params, what) dict
        -_parse_city(item) City | None
        -_parse_current(block) Reading
        -_parse_hourly(block, now) list~Reading~
    }

    class DemoWeatherClient {
        -cities: list~City~
        -now: Callable
        +search_cities(query, limit) list~City~
        +get_weather(city) tuple~Reading, list~Reading~~
        -_synthetic_reading(city, instant) Reading
    }

    class ReadingRepository {
        -db_path: str
        +init_schema() None
        +add_city(city: City, created_at: datetime) tuple~City, bool~
        +get_city(city_id: int) City | None
        +find_city_by_coords(lat, lon) City | None
        +list_cities() list~City~
        +delete_city(city_id: int) bool
        +save_readings(city_id: int, readings: list~Reading~, fetched_at: datetime) int
        +get_latest_reading(city_id: int) Reading | None
        +get_readings_since(city_id: int, since: datetime) list~Reading~
        +purge_readings_before(cutoff: datetime) int
        +add_rule(rule: AlertRule, created_at: datetime) AlertRule
        +list_rules() list~AlertRule~
        +delete_rule(rule_id: int) bool
        -_connect() sqlite3.Connection
    }

    class WeatherService {
        -provider: WeatherProvider
        -repository: ReadingRepository
        -now: Callable
        -cache_ttl: timedelta
        -retention: timedelta
        +search_cities(query: str) list~City~
        +add_favorite(city: City) tuple~City, bool~
        +remove_favorite(city_id: int) bool
        +list_favorites() list~City~
        +get_dashboard() list~dict~
        +get_history(city_id: int, hours: int) list~Reading~ | None
        +add_alert_rule(rule: AlertRule) AlertRule
        +list_alert_rules() list~AlertRule~
        +remove_alert_rule(rule_id: int) bool
        -_current_reading(city: City) tuple~Reading | None, str~
        -_fetch(city: City) tuple~Reading, list~Reading~~
        -_store(city_id: int, readings: list~Reading~) None
        -_purge_old() None
    }

    class DashboardController {
        -service: WeatherService
        -config: Config
        +blueprint: Blueprint
        +index()
        +health()
        +status()
        +search()
        +list_favorites()
        +add_favorite()
        +delete_favorite(city_id)
        +dashboard()
        +history(city_id)
        +list_alerts()
        +add_alert()
        +delete_alert(rule_id)
    }

    WeatherProvider <|-- OpenMeteoClient
    WeatherProvider <|-- DemoWeatherClient
    DashboardController --> WeatherService : usa
    WeatherService o-- WeatherProvider : inyectado
    WeatherService o-- ReadingRepository : inyectado
    WeatherService ..> AlertRule : evalúa
    ReadingRepository ..> City : persiste
    ReadingRepository ..> Reading : persiste
    ReadingRepository ..> AlertRule : persiste
    WeatherProvider ..> City : devuelve
    WeatherProvider ..> Reading : devuelve
    City "1" -- "0..*" Reading : tiene
    City "0..1" -- "0..*" AlertRule : ámbito
```

**Notas:**
- **`Config`** es un objeto de configuración simple (dataclass) construido en `config.py`. No es una clase de dominio.
- **Comportamiento de `WeatherService._current_reading(city)`:**
  1. Si la última lectura guardada se obtuvo hace menos de `cache_ttl`, la devuelve (`source: cache`).
  2. Si no, llama a `provider.get_weather` (con una línea INFO en el log), guarda la lectura actual y las horas recibidas, purga lo anterior a la retención y devuelve la lectura nueva (`source: api`).
  3. Si el proveedor lanza `ConnectionError`, devuelve la última lectura guardada (`source: stored`, `offline: true`), o `source: none` si no hay ninguna.
- **`get_dashboard`** nunca lanza por un fallo de la API y devuelve diccionarios con objetos de dominio; el controlador los convierte a JSON.
- **`add_favorite`**: usa `get_weather` para cargar las últimas 24 h; si falla, la ciudad se guarda igualmente (CU-01, flujo 4b).
- **`get_weather`** devuelve la lectura actual y el histórico de las últimas 24 h (ordenado, sin previsión futura) en una sola llamada de *forecast*.
- **Modo demo:** sin precarga ni favoritas sembradas. `demo.db` es solo otra ruta de BD; `DemoWeatherClient.get_weather` devuelve la lectura actual y 24 h de histórico sintético, con la misma forma que el cliente real, y el resto de la app no distingue el modo.

---

## 7. Esquema de la base de datos

```mermaid
erDiagram
    CITIES ||--o{ READINGS : "tiene"
    CITIES |o--o{ ALERT_RULES : "ámbito (NULL = global)"

    CITIES {
        INTEGER id PK "AUTOINCREMENT"
        TEXT name "NOT NULL"
        TEXT admin1 "NULL"
        TEXT country "NOT NULL"
        REAL latitude "NOT NULL"
        REAL longitude "NOT NULL"
        TEXT timezone "NOT NULL, p. ej. Europe/Madrid"
        INTEGER created_at "NOT NULL, Unix UTC"
    }

    READINGS {
        INTEGER id PK "AUTOINCREMENT"
        INTEGER city_id FK "NOT NULL, ON DELETE CASCADE"
        INTEGER observed_at "NOT NULL, Unix UTC"
        REAL temperature "°C"
        REAL apparent_temperature "°C"
        REAL humidity "%"
        REAL wind_speed "km/h"
        INTEGER weather_code "WMO"
        TEXT source "NOT NULL: current | hourly"
        INTEGER fetched_at "NOT NULL, Unix UTC"
    }

    ALERT_RULES {
        INTEGER id PK "AUTOINCREMENT"
        INTEGER city_id FK "NULL = global, ON DELETE CASCADE"
        TEXT metric "NOT NULL, CHECK en lista"
        TEXT operator "NOT NULL, CHECK en > >= < <="
        REAL threshold "NOT NULL"
        INTEGER created_at "NOT NULL, Unix UTC"
    }
```

**Restricciones e índices que no se ven en el diagrama:**

| Tabla | Restricción / índice | Motivo |
|-------|----------------------|--------|
| `cities` | `UNIQUE (latitude, longitude)` | Evitar favoritas duplicadas (RF-02 → 409). |
| `readings` | `UNIQUE (city_id, observed_at)` + inserción con `ON CONFLICT DO UPDATE` | No se duplican lecturas del mismo instante, y si la API repite una observación se actualiza su `fetched_at`, que es lo que usa la caché. |
| `readings` | (sin índice adicional) | El índice que crea `UNIQUE (city_id, observed_at)` ya cubre las consultas de última lectura e histórico; un `INDEX (city_id, observed_at)` aparte sería redundante. |
| `alert_rules` | `CHECK (metric IN ('temperature','apparent_temperature','humidity','wind_speed'))`, `CHECK (operator IN ('>','>=','<','<='))` | Validación también en la capa de datos. |
| (conexión) | `PRAGMA foreign_keys = ON` en cada conexión | SQLite no aplica `ON DELETE CASCADE` si no se activa. |

---

## 8. Plan de iteraciones

Seis iteraciones, en el orden acordado. Cada una se cierra cuando la compruebas tú y actualizo la bitácora. No empiezo la siguiente hasta que me la pidas.

### Iteración 1 — Esqueleto y configuración
- **Contenido:** `meteomonitor/__init__.py` (`create_app`), `config.py`, `controller.py` mínimo (`/`, `/health`, `/api/status`), `templates/index.html` provisional, `wsgi.py`, `requirements.txt` y `.gitignore`.
- **RF/RNF:** RNF-01, RNF-02 (propiedad), RNF-03 (base).
- **Comprobación:**
  - `python3 -m venv .venv`, `.venv/bin/pip install -r requirements.txt` y `.venv/bin/python wsgi.py`, **sin definir ninguna variable**.
  - `curl 127.0.0.1:8000/health` → `{"status":"ok"}`.
  - `curl 127.0.0.1:8000/api/status` → `refresh_seconds: 300`, `demo: false`. Con `METEOMONITOR_REFRESH_SECONDS=60` el valor cambia.
  - Con `METEOMONITOR_REFRESH_SECONDS=abc`, el arranque falla con un mensaje claro.
  - Opcional, para comprobar la portabilidad (RNF-02): `.venv/bin/gunicorn "meteomonitor:create_app()"` también arranca.

### Iteración 2 — Cliente de la API y modelos
- **Contenido:** `models.py` (`City`, `Reading` y códigos WMO; `AlertRule` llega en la iteración 4), `providers/base.py` (`WeatherProvider`), `providers/open_meteo.py` (`OpenMeteoClient`) y la ruta `/api/cities/search`. En esta iteración el controlador recibe el **proveedor** por constructor y lo usa directamente; `WeatherService` aparece en la iteración 3 y la búsqueda pasará a hacerse a través de él.
- **RF:** RF-01, RF-11.
- **Comprobación:**
  - `curl "127.0.0.1:8000/api/cities/search?q=Madrid"` → 200 con lista de ciudades (nombre, país, región, lat, lon, zona horaria).
  - Sin `q`, `?q=` o `?q=a` → 400 con `{"error": ...}` en español.
  - `?q=xqzvkwjj` → 200 con `[]`.
  - Con `METEOMONITOR_GEOCODING_URL=http://127.0.0.1:9/x` → 503 con `{"error": ...}` en español, sin traza, y el servidor sigue respondiendo.

### Iteración 3 — Repositorio SQLite y favoritas
- **Contenido:** `repository.py` (esquema de las tres tablas, creación de la BD al arrancar, CRUD de ciudades y `save_readings`; las consultas de lecturas y las reglas de alerta se añaden en la iteración 4) y `service.py` (`WeatherService`: `search_cities`, `add_favorite` —solo guarda la ciudad—, `remove_favorite` y `list_favorites`). El controlador pasa a recibir el servicio. Rutas `GET/POST/DELETE /api/cities` (las ciudades guardadas son las favoritas). La carga de lecturas se hace en la iteración 4.
- **RF:** RF-02, RF-03; RNF-04.
- **Comprobación:**
  - Con la BD borrada, al arrancar se crea `instance/meteomonitor.db` con las tres tablas (`sqlite3 instance/meteomonitor.db ".tables"`).
  - `POST /api/cities` con una ciudad de la búsqueda → 201 con su `id`; `GET /api/cities` la lista.
  - Repetir el POST → 409 en español, sin duplicar.
  - JSON incompleto o con latitud/longitud fuera de rango → 400 en español.
  - Reiniciar el servidor → las favoritas siguen ahí.
  - `DELETE /api/cities/<id>` → 204; si no existe → 404 con `{"error": ...}`; sus lecturas desaparecen (`select city_id, count(*) from readings group by city_id`).

### Iteración 4 — Servicio: caché, resiliencia, alertas y retención
- **Contenido:**
  - `AlertRule` en `models.py` y, en `ReadingRepository`, `get_latest_reading`, `get_readings_since`, `purge_readings_before` y el CRUD de reglas (obligatorios en esta iteración).
  - `WeatherService` con proveedor, repositorio, reloj, TTL de caché y retención inyectados: `add_favorite` carga y guarda las últimas 24 h (si la API falla, la ciudad se guarda igualmente y se registra un aviso), `get_dashboard` con caché y resiliencia, `get_history`, purga tras guardar y log INFO en cada llamada real a la API.
  - Rutas `/api/dashboard`, `/api/cities/<id>/history` y CRUD de `/api/alerts`.
  - `METEOMONITOR_CACHE_TTL_SECONDS` (ya definida en §5.4 y en `config.py`) se conecta al servicio.
- **RF:** RF-04 (datos), RF-05 (lado servidor), RF-06, RF-08, RF-09 (datos), RF-10, RF-12.
- **Comprobación:**
  - `POST /api/cities` con una ciudad nueva → unas 24 lecturas en `readings` (`sqlite3`).
  - Dos llamadas seguidas a `/api/dashboard` → como mucho una línea de llamada a la API en el log.
  - Con `METEOMONITOR_CACHE_TTL_SECONDS=1` y `METEOMONITOR_FORECAST_URL=http://127.0.0.1:9/x` → `/api/dashboard` responde 200 con `offline: true`, `source: stored` y la hora de la última lectura.
  - Regla `temperature > -50` (cumplida) aparece en `triggered_alerts`; `temperature > 80` no; probado con una regla global y otra de una ciudad.
  - Reglas inválidas → 400 en español; `DELETE` de una regla inexistente → 404.
  - Una lectura de hace 10 días insertada con `sqlite3` desaparece tras consultar `/api/dashboard`.
  - `/api/cities/<id>/history?hours=24` → lecturas ordenadas por hora, en tiempo Unix.

### Iteración 5 — Interfaz web con gráfica
- **Contenido:** `index.html`, `app.css`, `app.js` y Chart.js en `static/vendor/`. Incluye buscador, tarjetas, marcado de alertas, aviso "Sin conexión, datos de HH:MM", formulario y lista de reglas, gráfica de 24 h (sin selector de rango), *polling* según `/api/status` y pie con la atribución a Open-Meteo. HTML, un CSS y un JS sin librerías; Chart.js 4.6.2 servido desde `static/vendor/`.
- **RF:** RF-01…RF-11 desde la interfaz; RNF-09, RNF-10, RNF-11 y RNF-13.
- **Comprobación (en el navegador):**
  - Buscar «Valencia», añadirla y ver su tarjeta con datos reales; pulsarla y ver la gráfica de 24 h.
  - Crear una regla que se cumple (`temperatura > -50`): la tarjeta se marca en rojo; al borrarla, la marca desaparece.
  - Con `METEOMONITOR_REFRESH_SECONDS=10`, el panel se actualiza solo sin perder la gráfica seleccionada.
  - Con `METEOMONITOR_FORECAST_URL=http://127.0.0.1:9/x` y `METEOMONITOR_CACHE_TTL_SECONDS=1` aparece «Sin conexión, datos de HH:MM».
  - Eliminar la ciudad la quita del panel y de la gráfica.
  - Consola del navegador sin errores y sin peticiones a ningún CDN.

### Iteración 6 — Modo demo (versión mínima) y README
- **Condición de inicio:** empieza solo cuando el usuario haya verificado la iteración 5. Si no cabe en el plazo, el modo demo se descarta y se documenta como limitación; el README se hace igualmente.
- **Contenido:** `providers/demo.py` (`DemoWeatherClient`: datos sintéticos deterministas con ciclo diario y ruido acotado; `get_weather` devuelve la lectura actual y 24 h de histórico) y `data/demo_cities.json` (10 ciudades; Sevilla y Dubái con calor alto y Tarifa con viento fuerte, para que se vean las alertas). En `create_app`, selección del proveedor según `METEOMONITOR_DEMO`; `demo.db` es solo otra ruta de BD, sin siembra. Distintivo "MODO DEMO". `README.md` (unas 80 líneas) cuyo **camino principal es la ejecución en local**: instalación, arranque sin configuración, modo demo, tabla de variables, estructura, limitaciones y una línea con el comando de gunicorn. El despliegue solo aparece como mención, sin pasos.
- **RF:** RF-13.
- **Comprobación:**
  - Con el wifi apagado y `METEOMONITOR_DEMO=1`: buscar una ciudad, añadirla y ver datos y gráfica de 24 h.
  - Con una alerta que se cumple (p. ej. `temperatura > 30` con Sevilla), la tarjeta se marca en rojo; aparece "MODO DEMO".
  - Modo normal sin cambios (búsqueda y datos reales).
  - `gunicorn "meteomonitor:create_app()" --workers 1 --threads 4` sirve `/` y `/api/dashboard` con 200.
  - Clonar en una carpeta nueva y seguir solo el README funciona sin pasos extra.

### Matriz de trazabilidad (RF → iteración)

| RF | It. 1 | It. 2 | It. 3 | It. 4 | It. 5 | It. 6 |
|----|:-----:|:-----:|:-----:|:-----:|:-----:|:-----:|
| RF-01 | | ● | | | ● | |
| RF-02 | | | ● | | ● | |
| RF-03 | | | ● | | ● | |
| RF-04 | | | | ● | ● | |
| RF-05 | | | | ● | ● | |
| RF-06 | | | | ● | | |
| RF-07 | | | | ● | ● | |
| RF-08 | | | | ● | ● | |
| RF-09 | | | | ● | ● | |
| RF-10 | | | | ● | ● | |
| RF-11 | | ● | | | ● | |
| RF-12 | | | | ● | | |
| RF-13 | | | | | | ● |

Ninguna iteración incluye tareas de despliegue.

---

## 9. Trabajo futuro (fuera de la entrega)

- **Despliegue en un PaaS (p. ej. Render, plan gratuito).** El diseño ya lo permite (RNF-02): arranque con `gunicorn "meteomonitor:create_app()" --bind 0.0.0.0:$PORT --workers 1 --threads 4` y configuración por entorno. Limitaciones a tener en cuenta:
  - el disco es efímero, así que la BD SQLite se perdería en cada redeploy o reinicio (habría que usar un disco persistente o una BD gestionada);
  - el servicio se suspende por inactividad, lo que añade huecos al histórico.
- **Recogida de lecturas con la app cerrada** (tarea programada externa), que ahora se descarta por RNF-03.
- **Pronóstico de las próximas horas** en la gráfica.

---

## 10. Estado final (2026-12-14)

Las 6 iteraciones están implementadas. Diferencias respecto al diseño inicial, todas validadas por el usuario durante el desarrollo:

- **Proveedor:** `WeatherProvider` tiene `search_cities` (máximo 10 resultados) y `get_weather` (lectura actual y 24 h en una sola llamada), no `get_current` + `get_recent_hourly`.
- **Rutas:** las ciudades favoritas viven en `/api/cities`, no en `/api/favorites`.
- **Alertas:** un `city_id` inexistente en una regla da 400. La caché se mide con `fetched_at` y la purga se hace también en cada consulta de `/api/dashboard`.
- **Gráfica:** solo las últimas 24 h; el selector de 48 h y 7 días queda como mejora futura (RF-07, CU-04).
- **Modo demo:** versión mínima. RF-14 eliminado; sin favoritas ni reglas precargadas, `demo.db` es solo otra ruta de BD y el proveedor devuelve 24 h de histórico (RF-13).
- **Pruebas automáticas:** no se generaron (fuera del alcance de esta fase); el diseño con inyección de dependencias las permite.
