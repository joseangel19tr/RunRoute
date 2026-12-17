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
    return float(value) if value is not None else None


def _to_int(value):
    return int(float(value)) if value is not None else None


def _to_datetime(value):
    if value is None:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _coordinates(element):
    try:
        latitude = float(element.attrib["lat"])
        longitude = float(element.attrib["lon"])
    except (KeyError, ValueError) as error:
        raise ValueError("Punto GPX sin coordenadas válidas") from error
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


def _points_from_track(track, start_seq):
    points = []
    seq = start_seq
    segments = [element for element in track if _local(element.tag) == "trkseg"]
    for segment_index, segment in enumerate(segments):
        for element in segment:
            if _local(element.tag) == "trkpt":
                points.append(_parse_point(element, seq, segment_index))
                seq += 1
    return points


def _collect_points(tracks):
    points = []
    for track in tracks:
        points.extend(_points_from_track(track, len(points)))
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