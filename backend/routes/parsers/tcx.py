from datetime import datetime, timezone
from xml.etree.ElementTree import Element

from defusedxml import ElementTree as ET
from defusedxml.common import DefusedXmlException

from routes.canonical import ParsedActivity, ParsedPoint


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _children(element: Element, name: str) -> list[Element]:
    return [child for child in element if _local(child.tag) == name]


def _child(element: Element, name: str) -> Element | None:
    children = _children(element, name)
    return children[0] if children else None


def _child_text(element: Element, name: str) -> str | None:
    child = _child(element, name)
    if child is not None and child.text:
        return child.text.strip()
    return None


def _descendant_text(element: Element, name: str) -> str | None:
    for child in element.iter():
        if child is not element and _local(child.tag) == name and child.text:
            return child.text.strip()
    return None


def _to_float(value: str | None, field: str) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except ValueError as error:
        raise ValueError(f"Valor TCX no numérico en {field}") from error


def _to_int(value: str | None, field: str) -> int | None:
    number = _to_float(value, field)
    return int(number) if number is not None else None


def _to_datetime(value: str | None) -> datetime | None:
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("Hora TCX inválida") from error
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _coordinates(position: Element) -> tuple[float, float]:
    latitude = _to_float(
        _child_text(position, "LatitudeDegrees"), "LatitudeDegrees"
    )
    longitude = _to_float(
        _child_text(position, "LongitudeDegrees"), "LongitudeDegrees"
    )
    if latitude is None or longitude is None:
        raise ValueError("Posición TCX incompleta")
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        raise ValueError("Coordenadas TCX fuera de rango")
    return latitude, longitude


def _heart_rate(trackpoint: Element) -> int | None:
    heart_rate = _child(trackpoint, "HeartRateBpm")
    if heart_rate is None:
        return None
    return _to_int(_child_text(heart_rate, "Value"), "HeartRateBpm")


def _cadence(trackpoint: Element) -> int | None:
    cadence = _child_text(trackpoint, "Cadence")
    if cadence is None:
        cadence = _descendant_text(trackpoint, "RunCadence")
    return _to_int(cadence, "Cadence")


def _parse_point(
    trackpoint: Element, seq: int, segment_index: int
) -> ParsedPoint | None:
    position = _child(trackpoint, "Position")
    if position is None:
        return None
    latitude, longitude = _coordinates(position)
    return ParsedPoint(
        seq=seq,
        segment_index=segment_index,
        latitude=latitude,
        longitude=longitude,
        elevation_m=_to_float(
            _child_text(trackpoint, "AltitudeMeters"), "AltitudeMeters"
        ),
        recorded_at=_to_datetime(_child_text(trackpoint, "Time")),
        heart_rate=_heart_rate(trackpoint),
        cadence_raw=_cadence(trackpoint),
    )


def _points_from_track(
    track: Element, start_seq: int, segment_index: int
) -> list[ParsedPoint]:
    points: list[ParsedPoint] = []
    for trackpoint in _children(track, "Trackpoint"):
        point = _parse_point(
            trackpoint, start_seq + len(points), segment_index
        )
        if point is not None:
            points.append(point)
    return points


def _collect_points(activity: Element) -> list[ParsedPoint]:
    points: list[ParsedPoint] = []
    segment_index = 0
    laps = _children(activity, "Lap") or [activity]
    for lap in laps:
        first_track_in_lap = True
        for track in _children(lap, "Track"):
            candidate = (
                segment_index
                if first_track_in_lap
                else segment_index + 1
            )
            track_points = _points_from_track(
                track, len(points), candidate
            )
            if track_points:
                points.extend(track_points)
                segment_index = candidate
                first_track_in_lap = False
    return points


def _single_activity(root: Element) -> Element:
    activities = [
        element
        for element in root.iter()
        if _local(element.tag) == "Activity"
    ]
    if not activities:
        raise ValueError("El TCX no contiene una actividad")
    if len(activities) > 1:
        raise ValueError("El TCX contiene varias actividades")
    return activities[0]


def _creator(root: Element, activity: Element) -> str:
    creator = _child(activity, "Creator")
    if creator is not None:
        name = _child_text(creator, "Name")
        if name:
            return name[:100]
    author = _child(root, "Author")
    if author is not None:
        name = _child_text(author, "Name")
        if name:
            return name[:100]
    return ""


def parse_tcx(content: bytes) -> ParsedActivity:
    try:
        root = ET.fromstring(content)
    except (ET.ParseError, DefusedXmlException) as error:
        raise ValueError("Archivo TCX inválido") from error

    if _local(root.tag) != "TrainingCenterDatabase":
        raise ValueError("El archivo no es TCX")

    activity = _single_activity(root)
    points = _collect_points(activity)
    if not points:
        raise ValueError("El TCX no contiene puntos con posición")

    sport = activity.attrib.get("Sport", "running").strip().lower()
    return ParsedActivity(
        title="Actividad importada",
        sport=sport[:50] or "running",
        source_format="tcx",
        creator=_creator(root, activity),
        points=tuple(points),
    )