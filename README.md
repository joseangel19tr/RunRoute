# RunRoute

*Trim it. Share it. Run it.*

RunRoute convierte una carrera ya grabada en una ruta segura y
reutilizable. Importas el archivo de tu reloj o app, recortas el
inicio y el fin para no publicar la puerta de tu casa, y compartes
la ruta por link o la dejas privada.

No es otro Strava: no hay seguidores, comentarios ni retos. El
diferenciador es recortar bien y compartir sin exponer tu casa.

## Estado actual

Backend funcional en desarrollo. Todavía no hay frontend ni
credenciales: la API actual es una versión local de pruebas, sin
autenticación y con un dueño fijo, 
Lo que ya funciona:

- Importar actividades GPX, FIT y TCX, sueltas o dentro de un ZIP
  con una sola actividad. El formato se detecta por el contenido del
  archivo, no por la extensión.
- Crear una ruta manual desde coordenadas.
- Estadísticas calculadas en el backend: distancia, tiempo total y
  en movimiento, desnivel, ritmo medio, ritmo ajustado por pendiente
  (GAP), frecuencia cardíaca y cadencia cruda.
- Rutas privadas por defecto, con visibilidad privada, con link o
  pública en el modelo de datos.
- Validación de archivos hostiles: límite de 25 MB, ZIP leído en
  memoria sin extraer a disco, XML con lector seguro y rechazo de
  valores no finitos o físicamente absurdos.

Lo que sigue: recorte de ruta guardada, compartir por link,
credenciales JWT con permisos por dueño y frontend Angular con
Leaflet.

## Stack

- Django REST + GeoDjango
- PostgreSQL / PostGIS
- Docker Compose
- GitHub Actions para CI
- Angular + Leaflet (planeado)

## Cómo correrlo

Requisitos: Docker Desktop.

```powershell
docker compose up --build
docker compose exec backend python manage.py migrate
```

La API queda en `http://localhost:8000/api/routes/`, publicada solo
en `127.0.0.1`.

## Endpoints locales de prueba

| Método | Ruta | Qué hace |
|---|---|---|
| POST | `/api/routes/import/` | Sube un GPX, FIT, TCX o ZIP en el campo `file` |
| POST | `/api/routes/manual/` | Crea una ruta desde `title` y `coordinates` |
| GET | `/api/routes/` | Lista las rutas con sus estadísticas |
| GET | `/api/routes/<id>/` | Detalle de una ruta con sus puntos |

Ejemplo de importación:

```powershell
curl.exe -F "file=@C:\ruta\a\tu\actividad.gpx" http://localhost:8000/api/routes/import/
```

## Tests

```powershell
docker compose exec backend python manage.py test routes
```

La suite cubre los tres parsers, la detección de formato por
contenido, las estadísticas y el recorte como funciones puras, el
guardado transaccional, la API y los casos de fallo de archivos
hostiles o corruptos.

## Arquitectura

```text
archivo -> detección por contenido -> parser por formato
        -> modelo canónico -> validación -> estadísticas
        -> PostGIS (ruta privada)
```

- Un parser por formato (GPX, FIT, TCX), no por app. Todos producen
  el mismo modelo canónico de puntos.
- Las estadísticas son funciones puras sobre los puntos: no tocan la
  base de datos y se prueban solas.
- Dos puertas de guardado: actividades importadas, que exigen
  tiempos completos, y rutas manuales dibujadas, que nacen sin
  tiempo ni elevación. Lo desconocido se guarda como nulo, nunca
  como cero.
- La procedencia se guarda con cada ruta: formato de origen y app
  creadora.

## Privacidad

- Toda ruta nace privada. Nada se comparte por accidente.
- Los archivos reales de actividad contienen tu punto de inicio
  exacto: no los subas a repositorios públicos. Los tests usan
  archivos sintéticos con coordenadas ficticias.
- La cadencia se guarda cruda, tal como viene en el archivo, porque
  su unidad depende de la fuente.

## Decisiones

El historial de sesiones y el porqué de cada decisión están en
[`docs/DEVLOG.md`](docs/DEVLOG.md).