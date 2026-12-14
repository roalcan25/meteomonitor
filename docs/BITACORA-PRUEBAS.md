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
