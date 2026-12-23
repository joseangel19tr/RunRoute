from datetime import datetime, timedelta, timezone
from typing import Any

from django.test import SimpleTestCase
from garmin_fit_sdk import Encoder, Profile

from routes.parsers.fit import parse_fit
from routes.stats import compute_stats

BASE_TIME = datetime(2026, 12, 22, 14, 0, tzinfo=timezone.utc)


def _semicircles(degrees: float) -> int:
    return round(degrees * (2**31) / 180)


def _record(
    seconds: int, latitude: float | None = None, **fields: Any
) -> dict[str, Any]:
    record: dict[str, Any] = {
        "timestamp": BASE_TIME + timedelta(seconds=seconds),
        **fields,
    }
    if latitude is not None:
        record["position_lat"] = _semicircles(latitude)
        record["position_long"] = _semicircles(-98.0)
    return record


def _make_fit(
    records: list[dict[str, Any]],
    events: list[tuple[int, str]] | None = None,
) -> bytes:
    encoder = Encoder()
    encoder.on_mesg(
        Profile["mesg_num"]["FILE_ID"],
        {
            "manufacturer": "garmin",
            "type": "activity",
            "time_created": BASE_TIME,
        },
    )
    for seconds, event_type in events or []:
        encoder.on_mesg(
            Profile["mesg_num"]["EVENT"],
            {
                "timestamp": BASE_TIME + timedelta(seconds=seconds),
                "event": "timer",
                "event_type": event_type,
            },
        )
    for record in records:
        encoder.on_mesg(Profile["mesg_num"]["RECORD"], record)
    encoder.on_mesg(
        Profile["mesg_num"]["SESSION"],
        {
            "timestamp": BASE_TIME + timedelta(minutes=2),
            "start_time": BASE_TIME,
            "sport": "running",
        },
    )
    return encoder.close()


class FitParserTests(SimpleTestCase):
    def test_parses_activity_and_points(self) -> None:
        content = _make_fit(
            [
                _record(
                    0,
                    19.0,
                    enhanced_altitude=2100.0,
                    heart_rate=140,
                    cadence=80,
                ),
                _record(
                    30,
                    19.001,
                    enhanced_altitude=2105.0,
                    heart_rate=150,
                    cadence=81,
                ),
                _record(
                    60,
                    19.002,
                    enhanced_altitude=2110.0,
                    heart_rate=160,
                    cadence=82,
                ),
            ]
        )

        activity = parse_fit(content)

        self.assertEqual(activity.title, "Actividad importada")
        self.assertEqual(activity.sport, "running")
        self.assertEqual(activity.source_format, "fit")
        self.assertEqual(activity.creator, "garmin")
        self.assertEqual(len(activity.points), 3)

        first = activity.points[0]
        self.assertEqual(first.seq, 0)
        self.assertEqual(first.segment_index, 0)
        self.assertAlmostEqual(first.latitude, 19.0, delta=0.00001)
        self.assertAlmostEqual(first.longitude, -98.0, delta=0.00001)
        self.assertAlmostEqual(first.elevation_m or 0, 2100.0, delta=0.2)
        self.assertEqual(first.recorded_at, BASE_TIME)
        self.assertEqual(first.heart_rate, 140)
        self.assertEqual(first.cadence_raw, 80)

    def test_record_without_position_is_skipped(self) -> None:
        content = _make_fit(
            [
                _record(0, 19.0),
                _record(30, heart_rate=150),
                _record(60, 19.002),
            ]
        )

        activity = parse_fit(content)

        self.assertEqual(len(activity.points), 2)
        self.assertEqual([point.seq for point in activity.points], [0, 1])
        self.assertAlmostEqual(
            activity.points[1].latitude, 19.002, delta=0.00001
        )

    def test_pause_opens_new_segment(self) -> None:
        content = _make_fit(
            [
                _record(0, 19.0),
                _record(30, 19.001),
                _record(90, 19.002),
            ],
            events=[(0, "start"), (30, "stop"), (90, "start")],
        )

        activity = parse_fit(content)

        self.assertEqual(
            [point.segment_index for point in activity.points],
            [0, 0, 1],
        )

    def test_elevation_and_missing_elevation(self) -> None:
        content = _make_fit(
            [
                _record(0, 19.0, enhanced_altitude=2100.0),
                _record(30, 19.001),
                _record(60, 19.002, altitude=2110.0),
            ]
        )

        activity = parse_fit(content)

        self.assertAlmostEqual(
            activity.points[0].elevation_m or 0, 2100.0, delta=0.2
        )
        self.assertIsNone(activity.points[1].elevation_m)
        self.assertAlmostEqual(
            activity.points[2].elevation_m or 0, 2110.0, delta=0.2
        )

    def test_rejects_non_fit_content(self) -> None:
        with self.assertRaises(ValueError):
            parse_fit(b"<html>esto no es un FIT</html>")

    def test_rejects_fit_without_position(self) -> None:
        content = _make_fit([_record(0, heart_rate=140)])

        with self.assertRaises(ValueError):
            parse_fit(content)

    def test_rejects_out_of_range_coordinates(self) -> None:
        content = _make_fit([_record(0, 100.0), _record(30, 19.001)])

        with self.assertRaises(ValueError):
            parse_fit(content)

    def test_huge_jump_is_ignored_by_stats(self) -> None:
        content = _make_fit(
            [
                _record(0, 19.0),
                _record(30, 20.0),
                _record(60, 20.001),
            ]
        )

        activity = parse_fit(content)
        stats = compute_stats(activity.points)

        self.assertEqual(len(activity.points), 3)
        self.assertAlmostEqual(stats.distance_m, 111.2, delta=1.0)
    
   