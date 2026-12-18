from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from routes.canonical import ParsedActivity, ParsedPoint
from routes.models import Route, TrackPoint
from routes.services import create_manual_route, save_activity


def make_parsed_activity():
    start = datetime(2026, 12, 17, 14, 0, tzinfo=timezone.utc)
    points = tuple(
        ParsedPoint(
            seq=seq,
            segment_index=0,
            latitude=19.0 + seq * 0.001,
            longitude=-98.0,
            elevation_m=2100.0 + seq * 5,
            recorded_at=start + timedelta(seconds=seq * 30),
            heart_rate=140 + seq * 10,
            cadence_raw=80 + seq * 2,
        )
        for seq in range(3)
    )
    return ParsedActivity(
        title="Carrera de prueba",
        sport="running",
        source_format="gpx",
        creator="Zepp",
        points=points,
    )


class SaveActivityTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(username="jose")

    def test_saves_private_route_with_cached_stats(self):
        route = save_activity(self.owner, make_parsed_activity())

        self.assertEqual(route.owner, self.owner)
        self.assertEqual(route.visibility, Route.Visibility.PRIVATE)
        self.assertEqual(route.source_format, "gpx")
        self.assertEqual(route.creator, "Zepp")
        self.assertAlmostEqual(route.distance_m, 222.4, delta=1.0)
        self.assertEqual(route.duration_s, 60)
        self.assertEqual(route.moving_duration_s, 60)
        self.assertEqual(route.elevation_gain_m, 10.0)
        self.assertEqual(route.avg_hr, 145)
        self.assertEqual(route.max_hr, 160)
        self.assertEqual(route.avg_cadence_raw, 81)

        points = list(route.points.all())
        self.assertEqual([point.seq for point in points], [0, 1, 2])
        self.assertAlmostEqual(points[0].geom.x, -98.0)
        self.assertAlmostEqual(points[0].geom.y, 19.0)
        self.assertEqual(points[1].heart_rate, 150)
        self.assertEqual(points[1].cadence_raw, 82)

    def test_rejects_activity_with_missing_time(self):
        parsed = make_parsed_activity()
        broken_point = ParsedPoint(
            seq=1,
            segment_index=0,
            latitude=19.001,
            longitude=-98.0,
            elevation_m=2105.0,
            recorded_at=None,
            heart_rate=150,
            cadence_raw=82,
        )
        broken = ParsedActivity(
            title=parsed.title,
            sport=parsed.sport,
            source_format=parsed.source_format,
            creator=parsed.creator,
            points=(parsed.points[0], broken_point, parsed.points[2]),
        )

        with self.assertRaises(ValueError):
            save_activity(self.owner, broken)

        self.assertEqual(Route.objects.count(), 0)

    def test_failure_rolls_back_route(self):
        with patch.object(
            TrackPoint.objects,
            "bulk_create",
            side_effect=RuntimeError("falla simulada"),
        ):
            with self.assertRaises(RuntimeError):
                save_activity(self.owner, make_parsed_activity())

        self.assertEqual(Route.objects.count(), 0)


class ManualRouteTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(username="jose")

    def test_manual_route_has_no_time_or_elevation(self):
        route = create_manual_route(
            self.owner,
            "Ruta dibujada",
            [(19.0, -98.0), (19.001, -98.0)],
        )

        self.assertEqual(route.source_format, "manual")
        self.assertEqual(route.creator, "runroute")
        self.assertIsNone(route.started_at)
        self.assertIsNone(route.duration_s)
        self.assertIsNone(route.moving_duration_s)
        self.assertIsNone(route.elevation_gain_m)
        self.assertIsNone(route.elevation_loss_m)
        self.assertAlmostEqual(route.distance_m, 111.2, delta=1.0)

        points = list(route.points.all())
        self.assertEqual(len(points), 2)
        self.assertIsNone(points[0].recorded_at)
        self.assertIsNone(points[0].elevation_m)