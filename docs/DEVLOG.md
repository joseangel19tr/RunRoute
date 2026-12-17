# DEVLOG — RunRoute

Registro de sesiones: qué se construyó, qué se decidió y por qué.

## Sesión 1 — 17 dic 2026: esqueleto

- Repo creado y pusheado a GitHub (joseangel19tr/RunRoute).
- Django 5.2 + DRF con PostGIS en Docker Compose; el mismo compose
  corre en local y en GitHub Actions.
- Modelos Route y TrackPoint migrados. Decisiones:
  - Recorte no destructivo con trim_start_seq / trim_end_seq.
  - Visibilidad private / unlisted / public; la ruta nace privada.
  - Estadísticas cacheadas en Route al importar y recortar.
- Primer test: una ruta nueva nace privada, sin recorte y sin token.

## Decisión — 17 dic 2026: importación multi-formato

El usuario final es público general y no hará procesos largos de
exportación. RunRoute aceptará GPX, FIT y TCX (y ZIP) sin que el
usuario elija formato: un parser por formato produce un modelo
canónico único de puntos. Sobre ese modelo aplica gobernanza:
procedencia, validación de calidad, detección de duplicados,
privacidad por defecto y borrado real.

## Decisión: tres formas de crear una ruta

1. Crear en RunRoute: grabar con GPS o dibujar en el mapa.
2. Traer de otra app: se pregunta qué aplicación usa el usuario
   y se le muestra las acciones: conectar, exportar o subir.
3. Subir un archivo GPX, FIT, TCX o ZIP; el formato se detecta solo.

Todas las fuentes producen el mismo modelo canónico de puntos,
con procedencia registrada, y pasan por la misma gobernanza.
MVP: importar con guías por app + dibujar en el mapa.


## Sesión 2 — 17 dic 2026

- Modelo canónico (`canonical.py`): `ParsedPoint` y `ParsedActivity`
  inmutables, con procedencia (`creator`, `source_format`). Todos los
  parsers entregan esta forma; el resto del sistema no sabe el origen.
- Parser GPX (`parsers/gpx.py`) con defusedxml: ignora namespaces,
  busca FC y cadencia en extensiones, valida coordenadas.
- Estadísticas (`stats.py`) como función pura sobre puntos canónicos,
  con recorte por subrango sin borrar puntos. Reglas contrastadas con las usadas 
  Strava/Garmin: tiempo en movimiento por umbral de velocidad
  (0.9 m/s), saltos GPS imposibles ignorados (>15 m/s), pausas por
  huecos >30 s, desnivel con umbral de 3 m, FC y cadencia ponderadas
  por tiempo, ritmo ajustado por pendiente (GAP, modelo de Minetti).

Deuda conocida: filtro por precisión GPS y suavizado Kalman al grabar
en vivo, distancia reportada por el dispositivo en el parser FIT y
corrección de elevación contra terreno/barómetro. Requieren campos que
el modelo canónico aún no guarda.