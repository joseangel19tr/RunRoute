import math
from dataclasses import dataclass

from routes.canonical import ParsedPoint

EARTH_RADIUS_M = 6_371_008.8
PAUSE_GAP_S = 30
ELEVATION_THRESHOLD_M = 3.0
MOVING_SPEED_THRESHOLD_M_S = 0.9
MAX_PLAUSIBLE_SPEED_M_S = 15.0


@dataclass(frozen=True)
class RouteStats:
    distance_m: float
    duration_s: int
    moving_duration_s: int
    elevation_gain_m: float
    elevation_loss_m: float
    avg_hr: int | None
    max_hr: int | None
    avg_pace_s_per_km: float | None
    avg_cadence_raw: int | None
    grade_adjusted_pace_s_per_km: float | None


def _haversine_m(first: ParsedPoint, second: ParsedPoint) -> float:
    lat1 = math.radians(first.latitude)
    lat2 = math.radians(second.latitude)
    delta_lat = lat2 - lat1
    delta_lon = math.radians(second.longitude - first.longitude)
    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


def _slice_points(points, trim_start, trim_end):
    if trim_start < 0 or trim_start >= len(points):
        raise ValueError("trim_start fuera de rango")
    if trim_end is not None and (trim_end < trim_start or trim_end >= len(points)):
        raise ValueError("trim_end fuera de rango")
    if trim_end is None:
        return points[trim_start:]
    return points[trim_start : trim_end + 1]


def _gap_seconds(first, second):
    if first.recorded_at is None or second.recorded_at is None:
        return None
    return (second.recorded_at - first.recorded_at).total_seconds()


def _grade_factor(first, second, segment_distance_m):
    if first.elevation_m is None or second.elevation_m is None:
        return 1.0
    if segment_distance_m <= 0:
        return 1.0
    grade = (second.elevation_m - first.elevation_m) / segment_distance_m
    grade = max(-0.45, min(0.45, grade))
    cost = (
        155.4 * grade**5
        - 30.4 * grade**4
        - 43.3 * grade**3
        + 46.3 * grade**2
        + 19.5 * grade
        + 3.6
    )
    return cost / 3.6


def _distance_and_moving(points):
    distance_m = 0.0
    adjusted_distance_m = 0.0
    moving_duration_s = 0
    for first, second in zip(points, points[1:]):
        if first.segment_index != second.segment_index:
            continue
        gap = _gap_seconds(first, second)
        if gap is not None and gap > PAUSE_GAP_S:
            continue

        segment_distance_m = _haversine_m(first, second)

        if gap is None:
            # Ruta dibujada sin tiempos: la distancia cuenta, el tiempo no existe.
            distance_m += segment_distance_m
            adjusted_distance_m += segment_distance_m * _grade_factor(
                first, second, segment_distance_m
            )
            continue
        if gap <= 0:
            continue

        speed_m_s = segment_distance_m / gap
        if speed_m_s > MAX_PLAUSIBLE_SPEED_M_S:
            # Salto GPS imposible corriendo: no suma distancia ni tiempo.
            continue

        distance_m += segment_distance_m
        adjusted_distance_m += segment_distance_m * _grade_factor(
            first, second, segment_distance_m
        )
        if speed_m_s >= MOVING_SPEED_THRESHOLD_M_S:
            moving_duration_s += int(gap)
    return distance_m, adjusted_distance_m, moving_duration_s


def _elevation_change(points):
    gain_m = 0.0
    loss_m = 0.0
    reference = None
    for point in points:
        if point.elevation_m is None:
            continue
        if reference is None:
            reference = point.elevation_m
            continue
        difference = point.elevation_m - reference
        if difference >= ELEVATION_THRESHOLD_M:
            gain_m += difference
            reference = point.elevation_m
        elif difference <= -ELEVATION_THRESHOLD_M:
            loss_m += -difference
            reference = point.elevation_m
    return gain_m, loss_m


def _duration_s(points):
    times = [point.recorded_at for point in points if point.recorded_at]
    if len(times) < 2:
        return 0
    return int((times[-1] - times[0]).total_seconds())


def _time_weighted_average(points, attribute):
    weighted_total = 0.0
    total_seconds = 0.0
    for first, second in zip(points, points[1:]):
        value = getattr(first, attribute)
        gap = _gap_seconds(first, second)
        if value is None or gap is None or gap <= 0 or gap > PAUSE_GAP_S:
            continue
        weighted_total += value * gap
        total_seconds += gap
    if total_seconds == 0:
        values = [getattr(p, attribute) for p in points]
        values = [value for value in values if value is not None]
        if not values:
            return None
        return round(sum(values) / len(values))
    return round(weighted_total / total_seconds)


def compute_stats(points, trim_start=0, trim_end=None) -> RouteStats:
    selected = _slice_points(tuple(points), trim_start, trim_end)
    distance_m, adjusted_distance_m, moving_duration_s = _distance_and_moving(selected)
    elevation_gain_m, elevation_loss_m = _elevation_change(selected)

    heart_rates = [p.heart_rate for p in selected if p.heart_rate is not None]
    avg_hr = _time_weighted_average(selected, "heart_rate")
    max_hr = max(heart_rates) if heart_rates else None
    avg_cadence_raw = _time_weighted_average(selected, "cadence_raw")

    avg_pace = None
    grade_adjusted_pace = None
    if distance_m > 0 and moving_duration_s > 0:
        avg_pace = moving_duration_s / (distance_m / 1000)
    if adjusted_distance_m > 0 and moving_duration_s > 0:
        grade_adjusted_pace = moving_duration_s / (adjusted_distance_m / 1000)

    return RouteStats(
        distance_m=distance_m,
        duration_s=_duration_s(selected),
        moving_duration_s=moving_duration_s,
        elevation_gain_m=elevation_gain_m,
        elevation_loss_m=elevation_loss_m,
        avg_hr=avg_hr,
        max_hr=max_hr,
        avg_pace_s_per_km=avg_pace,
        avg_cadence_raw=avg_cadence_raw,
        grade_adjusted_pace_s_per_km=grade_adjusted_pace,
    )