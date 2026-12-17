from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class ParsedPoint:
    seq: int
    segment_index: int
    latitude: float
    longitude: float
    elevation_m: float | None
    recorded_at: datetime | None
    heart_rate: int | None
    cadence_raw: int | None


@dataclass(frozen=True)
class ParsedActivity:
    title: str
    sport: str
    source_format: str
    creator: str
    points: tuple[ParsedPoint, ...]