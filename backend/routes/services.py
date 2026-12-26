import math
from dataclasses import dataclass
from datetime import datetime
from typing import Sequence, cast

from django.contrib.auth.models import AbstractBaseUser
from django.contrib.gis.geos import Point
from django.db import transaction

from routes.canonical import ParsedActivity, ParsedPoint
from routes.models import Route, TrackPoint
from routes.stats import compute_stats

TITLE_MAX_LENGTH = 200
SPORT_MAX_LENGTH = 50
CREATOR_MAX_LENGTH = 100


@dataclass(frozen=True)
class _PointData:
    seq: int
    segment_index: int
    latitude: float
    longitude: float
    elevation_m: float | None
    recorded_at: datetime | None
    heart_rate: int | None
    cadence_raw: int | None


def _validate_coordinates(latitude: float, longitude: float) -> None:
    if not math.isfinite(latitude) or not -90 <= latitude <= 90:
        raise ValueError("Latitud fuera de rango")
    if not math.isfinite(longitude) or not -180 <= longitude <= 180:
        raise ValueError("Longitud fuera de rango")


def _validate_point_values(point: _PointData) -> None:
    if point.segment_index < 0:
        raise ValueError("Índice de segmento negativo")
    if point.elevation_m is not None and not math.isfinite(
        point.elevation_m
    ):
        raise ValueError("Elevación no válida")
    if point.heart_rate is not None and point.heart_rate < 0:
        raise ValueError("Frecuencia cardíaca negativa")
    if point.cadence_raw is not None and point.cadence_raw < 0:
        raise ValueError("Cadencia negativa")


def _validate_activity(parsed: ParsedActivity) -> None:
    if parsed.source_format == "manual":
        raise ValueError("Una ruta manual no entra por save_activity")
    if len(parsed.points) < 2:
        raise ValueError("La actividad necesita al menos dos puntos")

    previous_time = None
    for expected_seq, point in enumerate(parsed.points):
        if point.seq != expected_seq:
            raise ValueError("La secuencia de puntos no es continua")
        _validate_coordinates(point.latitude, point.longitude)
        _validate_point_values(
            _PointData(
                seq=point.seq,
                segment_index=point.segment_index,
                latitude=point.latitude,
                longitude=point.longitude,
                elevation_m=point.elevation_m,
                recorded_at=point.recorded_at,
                heart_rate=point.heart_rate,
                cadence_raw=point.cadence_raw,
            )
        )
        if point.recorded_at is None:
            raise ValueError("Actividad grabada/importada sin tiempo en un punto")
        if point.recorded_at.tzinfo is None:
            raise ValueError("El tiempo del punto no trae zona horaria")
        if previous_time is not None and point.recorded_at < previous_time:
            raise ValueError("Los tiempos de la actividad no van en orden")
        previous_time = point.recorded_at


def _save_route(
    *,
    owner: AbstractBaseUser,
    title: str,
    sport: str,
    source_format: str,
    creator: str,
    started_at: datetime | None,
    points: tuple[_PointData, ...],
    manual: bool,
) -> Route:
    # compute_stats solo lee atributos; _PointData tiene la misma forma.
    stats = compute_stats(cast(tuple[ParsedPoint, ...], points))

    with transaction.atomic():
        route = Route.objects.create(
            owner=owner,
            title=title[:TITLE_MAX_LENGTH],
            sport=sport[:SPORT_MAX_LENGTH],
            source_format=source_format,
            creator=creator[:CREATOR_MAX_LENGTH],
            started_at=started_at,
            distance_m=stats.distance_m,
            duration_s=None if manual else stats.duration_s,
            moving_duration_s=None if manual else stats.moving_duration_s,
            elevation_gain_m=stats.elevation_gain_m,
            elevation_loss_m=stats.elevation_loss_m,
            avg_pace_s_per_km=None if manual else stats.avg_pace_s_per_km,
            grade_adjusted_pace_s_per_km=(
                None if manual else stats.grade_adjusted_pace_s_per_km
            ),
            avg_hr=None if manual else stats.avg_hr,
            max_hr=None if manual else stats.max_hr,
            avg_cadence_raw=None if manual else stats.avg_cadence_raw,
        )
        TrackPoint.objects.bulk_create(
            [
                TrackPoint(
                    route=route,
                    seq=point.seq,
                    segment_index=point.segment_index,
                    geom=Point(point.longitude, point.latitude, srid=4326),
                    elevation_m=point.elevation_m,
                    recorded_at=point.recorded_at,
                    heart_rate=point.heart_rate,
                    cadence_raw=point.cadence_raw,
                )
                for point in points
            ]
        )
    return route


def save_activity(owner: AbstractBaseUser, parsed: ParsedActivity) -> Route:
    _validate_activity(parsed)
    points = tuple(
        _PointData(
            seq=point.seq,
            segment_index=point.segment_index,
            latitude=point.latitude,
            longitude=point.longitude,
            elevation_m=point.elevation_m,
            recorded_at=point.recorded_at,
            heart_rate=point.heart_rate,
            cadence_raw=point.cadence_raw,
        )
        for point in parsed.points
    )
    started_at = parsed.points[0].recorded_at
    return _save_route(
        owner=owner,
        title=parsed.title,
        sport=parsed.sport,
        source_format=parsed.source_format,
        creator=parsed.creator,
        started_at=started_at,
        points=points,
        manual=False,
    )


def create_manual_route(
    owner: AbstractBaseUser,
    title: str,
    coordinates: Sequence[tuple[float, float]],
    sport: str = "running",
) -> Route:
    clean_title = title.strip()
    if not clean_title:
        raise ValueError("La ruta manual necesita título")
    if len(coordinates) < 2:
        raise ValueError("La ruta manual necesita al menos dos puntos")

    points = []
    for seq, (latitude, longitude) in enumerate(coordinates):
        _validate_coordinates(latitude, longitude)
        points.append(
            _PointData(
                seq=seq,
                segment_index=0,
                latitude=latitude,
                longitude=longitude,
                elevation_m=None,
                recorded_at=None,
                heart_rate=None,
                cadence_raw=None,
            )
        )

    return _save_route(
        owner=owner,
        title=clean_title,
        sport=sport,
        source_format="manual",
        creator="runroute",
        started_at=None,
        points=tuple(points),
        manual=True,
    )