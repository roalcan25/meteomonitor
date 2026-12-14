# MeteoMonitor

Visualizador del tiempo en tiempo real. Busca ciudades, guárdalas como favoritas y consulta su tiempo actual
(se refresca solo), una gráfica de temperatura de las últimas 24 h y alertas por umbral.
Hecho con Python 3 + Flask, SQLite y Chart.js; los datos vienen de [Open-Meteo](https://open-meteo.com/) (gratuita, sin clave).

## Ejecución en local

Requisitos: Python 3.10 o superior e internet (salvo en modo demo).

```bash
git clone https://github.com/roalcan25/meteomonitor.git
cd meteomonitor
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python wsgi.py
```

Abre <http://127.0.0.1:8000>. No hay que configurar nada: la base de datos (`instance/meteomonitor.db`) se crea sola.
Escribe una ciudad, pulsa «Buscar» y luego «Añadir». Pulsa una tarjeta para ver su gráfica y crea alertas
(p. ej. temperatura > 30 °C) en la sección «Alertas».

## Modo demo (sin internet)

```bash
METEOMONITOR_DEMO=1 python wsgi.py     # Windows (PowerShell): $env:METEOMONITOR_DEMO=1; python wsgi.py
```

No hace ninguna llamada de red: el buscador usa 10 ciudades de un JSON local (Madrid, Barcelona, Valencia, Sevilla,
Bilbao, Tarifa, Lisboa, Buenos Aires, Ciudad de México y Dubái) y los datos son sintéticos pero deterministas
(ciclo día/noche más un ligero ruido). Sevilla y Dubái tienen calor alto y Tarifa viento fuerte, para ver las alertas.
Usa su propia base de datos (`instance/demo.db`, empieza vacía) y muestra el distintivo «MODO DEMO».

## Variables de entorno (todas opcionales)

| Variable (prefijo `METEOMONITOR_`) | Por defecto | Qué hace |
|------------------------------------|-------------|----------|
| `DEMO` | `0` | `1` activa el modo demo |
| `REFRESH_SECONDS` | `300` | Cada cuánto se refresca el panel en el navegador |
| `CACHE_TTL_SECONDS` | `600` | Antigüedad máxima de una lectura antes de volver a llamar a la API |
| `RETENTION_DAYS` | `7` | Días de histórico que se conservan |
| `HTTP_TIMEOUT` | `5` | Timeout (s) de las peticiones a Open-Meteo |
| `DB_PATH` / `DEMO_DB_PATH` | `instance/meteomonitor.db` / `instance/demo.db` | Rutas de la base de datos |
| `HOST` / `PORT` | `127.0.0.1` / `8000` | Dónde escucha `python wsgi.py` |
| `DEBUG` | `0` | `1` activa el modo debug de Flask |
| `GEOCODING_URL` / `FORECAST_URL` | URLs de Open-Meteo | Útiles para simular una API caída |

Un valor no válido detiene el arranque con un mensaje claro.

## Estructura

```
wsgi.py                  # arranque: python wsgi.py (o gunicorn wsgi:app)
meteomonitor/
  __init__.py            # create_app(): compone las dependencias
  config.py              # variables de entorno
  models.py              # City, Reading, AlertRule
  providers/             # WeatherProvider (base), OpenMeteoClient, DemoWeatherClient
  repository.py          # ReadingRepository (SQLite)
  service.py             # WeatherService (caché, resiliencia, alertas)
  controller.py          # DashboardController (rutas Flask)
  data/demo_cities.json  # ciudades del modo demo
  templates/ static/     # HTML, CSS, JS y Chart.js (en local, sin CDN)
docs/                    # 01-definicion.md (diseño) y BITACORA.md (desarrollo)
```

## Limitaciones conocidas

- Con la app cerrada no se guardan lecturas (el refresco lo hace el navegador), así que el histórico tiene huecos.
- Si la API no responde se muestran los últimos datos guardados con el aviso «Sin conexión»; el modo demo no se activa solo.
- Pensada para un único usuario y un único proceso (SQLite). La gráfica muestra solo las últimas 24 h.
- Open-Meteo da datos de modelo, no de una estación. No hay usuarios ni notificaciones. Despliegue en la nube: trabajo futuro.

## Servidor WSGI (opcional)

```bash
gunicorn "meteomonitor:create_app()" --workers 1 --threads 4
```

Datos meteorológicos: [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0).
