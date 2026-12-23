from collections.abc import Mapping, Sequence
from datetime import datetime, timezone

from garmin_fit_sdk import Decoder, Stream

from routes.canonical import ParsedActivity, ParsedPoint

Message = Mapping[str, object]

SEMICIRCLES_PER_180_DEGREES = 2**31


def _timestamp(value: object) -> datetime | None:
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _segment_boundaries(events: Sequence[Message]) -> list[datetime]:
    boundaries: list[datetime] = []
    stopped = False
    for event in events:
        if event.get("event") != "timer":
            continue
        timestamp = _timestamp(event.get("timestamp"))
        event_type = event.get("event_type")
        if event_type in {"stop", "stop_all"}:
            stopped = True
        elif event_type in {"start", "start_all"} and stopped:
            if timestamp is not None:
                boundaries.append(timestamp)
            stopped = False
    return boundaries


def _segment_index(
    timestamp: datetime | None, boundaries: Sequence[datetime]
) -> int:
    if timestamp is None:
        return 0
    return sum(1 for boundary in boundaries if timestamp >= boundary)


def _degrees(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) * (180 / SEMICIRCLES_PER_180_DEGREES)


def _optional_float(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _optional_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def _elevation(record: Message) -> float | None:
    enhanced = _optional_float(record.get("enhanced_altitude"))
    if enhanced is not None:
        return enhanced
    return _optional_float(record.get("altitude"))


def _points(
    records: Sequence[Message], boundaries: Sequence[datetime]
) -> tuple[ParsedPoint, ...]:
    points: list[ParsedPoint] = []
    for record in records:
        latitude = _degrees(record.get("position_lat"))
        longitude = _degrees(record.get("position_long"))
        if latitude is None or longitude is None:
            continue
        if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            raise ValueError("Coordenadas FIT fuera de rango")
        timestamp = _timestamp(record.get("timestamp"))
        points.append(
            ParsedPoint(
                seq=len(points),
                segment_index=_segment_index(timestamp, boundaries),
                latitude=latitude,
                longitude=longitude,
                elevation_m=_elevation(record),
                recorded_at=timestamp,
                heart_rate=_optional_int(record.get("heart_rate")),
                cadence_raw=_optional_int(record.get("cadence")),
            )
        )
    return tuple(points)


def _first_text(
    messages: Sequence[Message], field: str, default: str
) -> str:
    for message in messages:
        value = message.get(field)
        if value is not None and str(value):
            return str(value)
    return default


def parse_fit(content: bytes) -> ParsedActivity:
    stream = Stream.from_byte_array(bytearray(content))
    messages, errors = Decoder(stream).read()
    if errors:
        raise ValueError("El archivo no es un FIT válido")

    boundaries = _segment_boundaries(messages.get("event_mesgs", []))
    points = _points(messages.get("record_mesgs", []), boundaries)
    if not points:
        raise ValueError("El FIT no contiene puntos con posición")

    return ParsedActivity(
        title="Actividad importada",
        sport=_first_text(messages.get("session_mesgs", []), "sport", "running"),
        source_format="fit",
        creator=_first_text(messages.get("file_id_mesgs", []), "manufacturer", ""),
        points=points,
    )