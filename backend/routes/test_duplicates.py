from datetime import datetime, timedelta, timezone
from typing import cast

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase, APIClient

from routes.canonical import ParsedActivity, ParsedPoint
from routes.fingerprint import activity_fingerprint
from routes.models import Route
from routes.services import create_manual_route, save_activity_result

START = datetime(2026, 12, 29, 14, 0, tzinfo=timezone.utc)


def make_point(seq: int, **overrides: object) -> ParsedPoint:
    values: dict[str, object] = {
        "seq": seq,
        "segment_index": 0,
        "latitude": 19.0 + seq * 0.001,
        "longitude": -98.0,
        "elevation_m": 2100.0,
        "recorded_at": START + timedelta(seconds=30 * seq),
        "heart_rate": 140,
        "cadence_raw": 80,
    }
    values.update(overrides)
    return ParsedPoint(**values)  # type: ignore[arg-type]


def make_activity(**overrides: object) -> ParsedActivity:
    values: dict[str, object] = {
        "title": "Carrera",
        "sport": "running",
        "source_format": "gpx",
        "creator": "Zepp",
        "points": (make_point(0), make_point(1)),
    }
    values.update(overrides)
    return ParsedActivity(**values)  # type: ignore[arg-type]


class FingerprintTests(SimpleTestCase):
    def test_same_points_produce_same_fingerprint(self) -> None:
        first = activity_fingerprint((make_point(0), make_point(1)))
        second = activity_fingerprint(
            (
                make_point(0, heart_rate=150, elevation_m=2200.0),
                make_point(1, heart_rate=155, elevation_m=2205.0),
            )
        )

        self.assertEqual(first, second)
        self.assertEqual(len(first), 64)

    def test_different_time_produces_different_fingerprint(self) -> None:
        first = activity_fingerprint((make_point(0), make_point(1)))
        second = activity_fingerprint(
            (
                make_point(0),
                make_point(
                    1,
                    recorded_at=START + timedelta(seconds=31),
                ),
            )
        )

        self.assertNotEqual(first, second)

    def test_missing_time_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            activity_fingerprint(
                (make_point(0, recorded_at=None), make_point(1))
            )


class DuplicateServiceTests(TestCase):
    def setUp(self) -> None:
        self.owner = get_user_model().objects.create_user(
            username="jose"
        )

    def test_second_import_returns_existing_route(self) -> None:
        first = save_activity_result(self.owner, make_activity())
        second = save_activity_result(
            self.owner,
            make_activity(title="Otro título", creator="Strava"),
        )

        self.assertTrue(first.created)
        self.assertFalse(second.created)
        self.assertEqual(first.route.id, second.route.id)
        self.assertEqual(Route.objects.count(), 1)

    def test_another_owner_can_import_same_activity(self) -> None:
        other = get_user_model().objects.create_user(username="otra")
        save_activity_result(self.owner, make_activity())
        result = save_activity_result(other, make_activity())

        self.assertTrue(result.created)
        self.assertEqual(Route.objects.count(), 2)

    def test_manual_routes_can_repeat(self) -> None:
        coordinates = [(19.0, -98.0), (19.001, -98.0)]
        first = create_manual_route(self.owner, "Ruta", coordinates)
        second = create_manual_route(self.owner, "Ruta", coordinates)

        self.assertNotEqual(first.id, second.id)
        self.assertIsNone(first.activity_fingerprint)
        self.assertIsNone(second.activity_fingerprint)
        self.assertEqual(Route.objects.count(), 2)


GPX = b"""<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="Zepp"
     xmlns="http://www.topografix.com/GPX/1/1">
  <trk><name>Carrera</name><trkseg>
    <trkpt lat="19.0" lon="-98.0">
      <ele>2100.0</ele><time>2026-12-29T14:00:00Z</time>
    </trkpt>
    <trkpt lat="19.001" lon="-98.0">
      <ele>2105.0</ele><time>2026-12-29T14:00:30Z</time>
    </trkpt>
  </trkseg></trk>
</gpx>
"""


class DuplicateApiTests(APITestCase):
    def setUp(self) -> None:
        user = get_user_model().objects.create_user(username="jose")
        cast(APIClient, self.client).force_authenticate(user=user)
        
    def test_second_upload_returns_existing_route(self) -> None:
        first = cast(
            Response,
            self.client.post(
                reverse("route-import"),
                {
                    "file": SimpleUploadedFile(
                        "carrera.gpx", GPX, content_type="application/gpx+xml"
                    )
                },
                format="multipart",
            ),
        )
        second = cast(
            Response,
            self.client.post(
                reverse("route-import"),
                {
                    "file": SimpleUploadedFile(
                        "copia.gpx", GPX, content_type="application/gpx+xml"
                    )
                },
                format="multipart",
            ),
        )

        first_data = cast(dict, first.data)
        second_data = cast(dict, second.data)
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertFalse(first_data["duplicate"])
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertTrue(second_data["duplicate"])
        self.assertEqual(first_data["id"], second_data["id"])
        self.assertIn("detail", second_data)
        self.assertEqual(Route.objects.count(), 1)