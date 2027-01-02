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

## Sesión 3 guardar en base de datos

- Modelos ajustados: procedencia en dos campos (`creator`,
  `source_format`), caché de ampliada esto para guardar mas parametros (tiempo en
  movimiento, ritmo, GAP, cadencia) y tiempos nulos para rutas
  dibujadas. Una CheckConstraint impide que una ruta manual tenga
  hora de inicio o que una importada/grabada carezca de ella.
- Desnivel nulo cuando no hay elevación: una ruta dibujada o un GPX
  sin `<ele>` tienen desnivel desconocido, no cero. Guardar 0 sería
  afirmar una ruta plana que nunca se midió.
- Capa de servicios (`services.py`) con dos puertas de entrada:
  `save_activity` para actividades grabadas/importadas, que rechaza
  tiempos faltantes o fuera de orden, y `create_manual_route` para
  rutas dibujadas, que no pasa por parser ni modelo canónico.
  Ambas comparten un núcleo privado de guardado con transacción
  (todo o nada) y `bulk_create` para los puntos.
- 16 tests en verde, incluidos guardado con estadísticas cacheadas,
  rechazo por tiempos faltantes, rollback ante una falla simulada
  y ruta manual sin tiempos ni desnivel.

## Sesión 4 — 22 dic 2026: parser FIT

- Se agrego el parser FIT (`parsers/fit.py`) con `garmin-fit-sdk`, el SDK oficial de Garmin. Este sirve como adaptador hacia el modelo canónico: entrega el mismo `ParsedActivity` que el parser GPX, así que estadísticas y
  guardado no cambian.
- Conversiones y reglas: coordenadas de semicírculos a grados,
  records sin posición se saltan, pausa y reanudación del
  temporizador abren un `segment_index` nuevo, altitud desde
  `enhanced_altitude` o `altitude` (sin ninguna, `None`), deporte
  desde `session_mesgs`, procedencia desde `file_id_mesgs` y título
  por defecto porque FIT no trae título. Archivo inválido o sin
  puntos con posición: `ValueError`, mismo contrato que GPX.
- Tests con FIT sintético generado con el `Encoder` del SDK y
  coordenadas ficticias, sin subir archivos reales. En caso de coordenadas fuera de rango se rechazan en el parser, y un
  salto enorme dentro del planeta lo acepta el parser pero lo ignora
  `stats.py` por velocidad imposible (>15 m/s). Cada fallo se prueba
  en la capa responsable. 

## Sesión 5 — 23 dic 2026: parser TCX

- Parser TCX (`parsers/tcx.py`), tercer adaptador de modelos para parser 
  hacia el modelo canónico. Con GPX y FIT ya están los tres formatos
  del MVP; se agregará detección automática de formato después, para que el
  enrutador no tenga que rechazar un formato planeado.
- Se enlistó  `Lap` ya que  no es un segmento: el auto-lap por kilómetro no corta la ruta. El primer `Track` de cada `Lap` continúa el segmento anterior
  y solo un `Track` adicional dentro del mismo `Lap` abre
  `segment_index` nuevo, que es donde el reloj marca pausa y
  reanudación. Un `Track` vacío no abre segmento fantasma.
- Trackpoint sin `Position` se salta; `Position` incompleta, no
  numérica, `NaN` o fuera de rango rechaza el archivo con
  `ValueError`. Varias `Activity` o un TCX solo de `Courses` también
  se rechazan, en vez de quedarse con la primera en silencio.
  `creator` recortado a 100 caracteres, el `max_length` del modelo.

## Sesión 6 — 23 dic 2026: detección automática de formato

- Puerta única `parse_activity(content)` en `parsers/detect.py`:
  recibe los bytes de la subida y enruta al parser correcto sin
  preguntar el formato y sin confiar en la extensión, que ni
  siquiera recibe. ZIP por firma `PK`, FIT por la marca `.FIT` del
  encabezado, GPX y TCX por la etiqueta raíz del XML.
- ZIP es contenedor, no parser: se lee en memoria, nunca se extrae
  a disco, así un nombre tipo `../../algo` no tiene dónde escribir.
  Entra solo si trae exactamente una actividad; con varias se
  rechaza por ambiguo, anidado se rechaza sin recursión, y basura
  típica como `__MACOSX` o un `readme.txt` se ignora.
 límite de 25 MB antes de parsear y límite de
  25 MB al contenido descomprimido, revisado contra el tamaño
  declarado y leyendo con tope.
- UI/UX: error propio `UnsupportedActivityFile`, subclase de
  `ValueError`, con un solo mensaje claro para el usuario en vez
  del error interno de cada parser.

## Sesión 7 — 23 dic 2026: API mínima local para prueba de campo

- Endpoints sin credenciales, solo para localhost: `POST /api/routes/import/`,
  `POST /api/routes/manual/`, `GET /api/routes/` y `GET /api/routes/<id>/`.
- `AllowAny` y dueño local fijo `local-test . La sesión de
  API real lo reemplaza por JWT y permisos por dueño.
- Las vistas delegan en `parse_activity`, `save_activity` y
  `create_manual_route`; errores de parser/servicio salen como 400 con
  mensaje en español.
- Serializers: lista con estadísticas cacheadas y conteo de puntos; detalle
  con puntos y latitud/longitud separadas. No se exponen dueño ni token.
- Prueba de humo contra el servidor real: ruta manual creada y listada.

## Prueba de campo — 24 y 25 dic 2026

- Corrida real exportada de Zepp (GPX, 1,067 puntos) importada por la API
  local. RunRoute calculó 4.904 km contra 4.90 km de Zepp: la distancia
  cuadra.
- Diferencias explicadas por reglas de cálculo: tiempo en movimiento
  27:05 contra 27:54 de Zepp (umbral de detenido 0.9 m/s), ritmo
  5'31"/km contra 5'39"/km, desnivel +31/−35 m contra +45/−52 m
  (umbral de elevación 3 m, más conservador).
- Cadencia confirmada con dato real: el GPX guarda cadencia por pierna
  (78 cruda contra 157 spm de Zepp). El front mostrará el doble como spm.
- FC máxima del archivo 186 contra 188 en Zepp: el GPX muestrea cada
  2 s y el pico quedó entre puntos exportados.
- QA con el archivo real: extensión falsa entra por contenido, ZIP con
  una actividad entra, ZIP con dos se rechaza con mensaje claro.
- Hallazgo: importar el mismo archivo dos veces crea rutas duplicadas.

## Sesión 8 — 25 dic 2026:correciones tras auditoría

Una auditoría externa del repo reprodujo fallos con archivos
hostiles o corruptos. Se adjudicó punto por punto contra el código
y se corrigió en la capa responsable de cada fallo.

### Qué se corrigió

- **Puerto solo en localhost.** La API de pruebas no tiene
  credenciales; publicarla en todas las interfaces la exponía a la
  red local. Ahora el compose publica `127.0.0.1:8000`.
- **Validación en dos capas.** El parser GPX rechaza valores no
  numéricos o no finitos (`nan`, `inf`) con `ValueError`; servicios
  rechaza lo físicamente absurdo (FC o cadencia negativas, elevación
  no finita, segmento negativo) y recorta título, deporte y creador
  a los límites del modelo en vez de tronar con 500.
- **ZIP dañado o cifrado** se rechaza limpio: la lectura de entradas
  convierte `BadZipFile` y `RuntimeError` en el mensaje de archivo
  no válido.
- **JSON que no es objeto** en la ruta manual responde 400, no 500.
- **Segmentos GPX con contador global:** un segundo `<trk>` abre
  segmento nuevo en vez de pegarse al primero.
- **Defaults seguros:** `DEBUG` apagado si falta configuración y la
  app no arranca sin `DJANGO_SECRET_KEY` en el entorno. Sin clave
  de respaldo escrita en el código; la de desarrollo vive solo en
  el compose local.
- **Limpieza:** fuera el índice `(route, seq)` redundante con el
  constraint único (migración `0003`), `point_count` con
  `annotate(Count("points"))` en vez de una consulta por ruta,
  import sobrante fuera y README con estado real y pasos de
  arranque.

### Tests

8 tests nuevos en `test_hardening.py`, uno por fallo reproducido,
en la capa que lo arregló. Suite en 60 tests.

### Deuda que sigue abierta

- Duplicados: importar el mismo archivo dos veces crea dos rutas.
  Es diseño de gobernanza, no parche: falta definir la huella de
  actividad y si se rechaza o se devuelve la ruta existente.
- Recorte de ruta guardada y compartir por link.
- Credenciales JWT y permisos por dueño; la API local sigue sin
  autenticación y no debe exponerse.
- Frontend Angular con Leaflet.

## Sesión 9 — 29 dic 2026: duplicados por huella de actividad

Importar el mismo archivo dos veces ya no crea otra ruta. Cada
actividad importada guarda una huella SHA-256 de sus puntos
normalizados (segmento, latitud, longitud y hora en UTC), sin
título, creador ni formato. La unicidad es por dueño y la hace
cumplir un constraint de PostgreSQL, no solo una consulta previa.

Decisión de producto: si la actividad ya existe, la API devuelve
la ruta existente con 200, `duplicate: true` y un mensaje claro,
en vez de rechazar la importación. Una actividad nueva responde
201. Las rutas manuales no tienen huella y pueden repetirse.

Las rutas anteriores a la huella se rellenaron con una migración
de datos que asigna la huella solo a la copia más antigua de cada
grupo duplicado, sin borrar nada. Verificado con el GPX real de
campo: reimportarlo devuelve la primera copia.

7 tests nuevos en `test_duplicates.py`. Suite en 67 tests.

## Sesión 10 — 1 ene 2027: recorte guardado y compartir por link

Recortar una ruta guardada ya funciona por API:
`PATCH /api/routes/<id>/trim/` recibe `trim_start_seq` y
`trim_end_seq` como números de punto enteros. No se borran puntos;
solo cambia el rango visible y las estadísticas cacheadas se
recalculan del tramo conservado con `compute_stats`, así que el
recorte es reversible. Rango fuera de la ruta, decimales, booleanos
o un solo punto responden 400 sin tocar la ruta.

Compartir por link: `POST /api/routes/<id>/share/` genera un token
con `secrets.token_urlsafe`, pone la visibilidad en `unlisted` y
devuelve la ruta del link. Compartir dos veces devuelve el mismo
token para no romper el link ya enviado. `DELETE` en el mismo
endpoint revoca: borra el token, regresa a privada y el link viejo
responde 404.

El link público `GET /api/routes/shared/<token>/` usa un serializer
aparte que filtra los puntos al rango recortado antes de responder
y no expone dueño, creador, formato ni token. Lo compartido nunca
incluye el tramo recortado.

Verificado con la ruta real de prueba en fomato gpx

9 tests nuevos en `test_trim_share.py`. Suite en 76 tests.

### Deuda que sigue abierta

- Credenciales JWT y permisos por dueño; la API local sigue sin
  autenticación, con dueño fijo y solo en 127.0.0.1.
- Borrar ruta y sus puntos.
- Frontend Angular con Leaflet: mapa, sliders de recorte y dibujo.
- Rotar el token de un link sin revocarlo por completo.