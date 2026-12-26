import math
from datetime import datetime, timezone

from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException

from routes.canonical import ParsedActivity, ParsedPoint


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _child_text(element, name):
    for child in element:
        if _local(child.tag) == name and child.text:
            return child.text.strip()
    return None


def _descendant_text(element, name):
    for child in element.iter():
        if child is not element and _local(child.tag) == name and child.text:
            return child.text.strip()
    return None


def _to_float(value):
    if value is None:
        return None
    try:
        number = float(value)
    except ValueError as error:
        raise ValueError("Valor GPX no numérico") from error
    if not math.isfinite(number):
        raise ValueError("Valor GPX no finito")
    return number


def _to_int(value):
    if value is None:
        return None
    number =_to_float(value)
    if number is None:
        return None
    return int(number)


def _to_datetime(value):
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("Hora GPX inválida") from error
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _coordinates(element):
    try:
        latitude = float(element.attrib["lat"])
        longitude = float(element.attrib["lon"])
    except (KeyError, ValueError) as error:
        raise ValueError("Punto GPX sin coordenadas válidas") from error
    if not math.isfinite(latitude) or not math.isfinite(longitude):
        raise ValueError("Coordenadas fuera de rango")
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError("Coordenadas fuera de rango")
    return latitude, longitude


def _parse_point(element, seq, segment_index):
    latitude, longitude = _coordinates(element)
    return ParsedPoint(
        seq=seq,
        segment_index=segment_index,
        latitude=latitude,
        longitude=longitude,
        elevation_m=_to_float(_child_text(element, "ele")),
        recorded_at=_to_datetime(_child_text(element, "time")),
        heart_rate=_to_int(_descendant_text(element, "hr")),
        cadence_raw=_to_int(_descendant_text(element, "cad")),
    )


def _points_from_track(track, start_seq, start_segment):
    points = []
    seq = start_seq
    segment_index = start_segment
    segments = [element for element in track if _local(element.tag) == "trkseg"]
    for segment in segments:
        segment_points = []
        for element in segment:
            if _local(element.tag) == "trkpt":
                segment_points.append(
                    _parse_point(element, seq, segment_index)
                )
                seq += 1
        if segment_points:
            points.extend(segment_points)
            segment_index += 1
    return points, segment_index


def _collect_points(tracks):
    points = []
    segment_index = 0
    for track in tracks:
        track_points, segment_index = _points_from_track(
            track, len(points), segment_index
        )
        points.extend(track_points)
    return points


def parse_gpx(content: bytes) -> ParsedActivity:
    try:
        root = ET.fromstring(content)
    except (ET.ParseError, DefusedXmlException) as error:
        raise ValueError("Archivo GPX inválido") from error

    if _local(root.tag) != "gpx":
        raise ValueError("El archivo no es GPX")

    tracks = [element for element in root.iter() if _local(element.tag) == "trk"]
    points = _collect_points(tracks)
    if not points:
        raise ValueError("El GPX no contiene puntos de ruta")

    title = "Actividad importada"
    sport = "running"
    if tracks:
        title = _child_text(tracks[0], "name") or title
        sport = _child_text(tracks[0], "type") or sport

    return ParsedActivity(
        title=title,
        sport=sport,
        source_format="gpx",
        creator=root.attrib.get("creator", ""),
        points=tuple(points),
    )