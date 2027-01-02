import io
import math
import zipfile
from datetime import datetime, timedelta, timezone
from typing import cast

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase,APIClient

from routes.canonical import ParsedActivity, ParsedPoint
from routes.models import Route
from routes.parsers.detect import UnsupportedActivityFile, parse_activity
from routes.parsers.gpx import parse_gpx
from routes.services import save_activity

START = datetime(2026, 12, 25, 14, 0, tzinfo=timezone.utc)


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


class ServiceHardeningTests(TestCase):
    def setUp(self) -> None:
        self.owner = get_user_model().objects.create_user(
            username="jose"
        )

    def test_long_metadata_is_truncated_not_rejected(self) -> None:
        route = save_activity(
            self.owner,
            make_activity(
                title="x" * 300,
                sport="y" * 80,
                creator="z" * 150,
            ),
        )

        self.assertEqual(len(route.title), 200)
        self.assertEqual(len(route.sport), 50)
        self.assertEqual(len(route.creator), 100)

    def test_negative_heart_rate_is_rejected(self) -> None:
        activity = make_activity(
            points=(make_point(0), make_point(1, heart_rate=-5))
        )

        with self.assertRaises(ValueError):
            save_activity(self.owner, activity)
        self.assertEqual(Route.objects.count(), 0)

    def test_nan_elevation_is_rejected(self) -> None:
        activity = make_activity(
            points=(
                make_point(0),
                make_point(1, elevation_m=math.nan),
            )
        )

        with self.assertRaises(ValueError):
            save_activity(self.owner, activity)
        self.assertEqual(Route.objects.count(), 0)


GPX_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="Zepp"
     xmlns="http://www.topografix.com/GPX/1/1"
     xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">
  {tracks}
</gpx>
"""

TRACK_TEMPLATE = """<trk><name>Tramo</name><trkseg>
  <trkpt lat="{lat}" lon="-98.0">
    <ele>{ele}</ele>
    <time>2026-12-25T14:00:00Z</time>
    <extensions><gpxtpx:TrackPointExtension>
      <gpxtpx:hr>{hr}</gpxtpx:hr>
    </gpxtpx:TrackPointExtension></extensions>
  </trkpt>
  <trkpt lat="{lat2}" lon="-98.0">
    <ele>2105.0</ele>
    <time>2026-12-25T14:00:30Z</time>
  </trkpt>
</trkseg></trk>"""


def make_gpx(tracks: str) -> bytes:
    return GPX_TEMPLATE.format(tracks=tracks).encode()


class GpxHardeningTests(SimpleTestCase):
    def test_infinite_heart_rate_is_rejected(self) -> None:
        content = make_gpx(
            TRACK_TEMPLATE.format(lat=19.0, lat2=19.001, ele=2100, hr="inf")
        )

        with self.assertRaises(ValueError):
            parse_gpx(content)

    def test_nan_elevation_is_rejected(self) -> None:
        content = make_gpx(
            TRACK_TEMPLATE.format(lat=19.0, lat2=19.001, ele="nan", hr=140)
        )

        with self.assertRaises(ValueError):
            parse_gpx(content)

    def test_second_track_opens_new_segment(self) -> None:
        content = make_gpx(
            TRACK_TEMPLATE.format(lat=19.0, lat2=19.001, ele=2100, hr=140)
            + TRACK_TEMPLATE.format(
                lat=19.010, lat2=19.011, ele=2110, hr=145
            )
        )

        activity = parse_gpx(content)

        self.assertEqual(
            [point.segment_index for point in activity.points],
            [0, 0, 1, 1],
        )


class DetectHardeningTests(SimpleTestCase):
    def test_zip_with_damaged_crc_is_rejected(self) -> None:
        buffer = io.BytesIO()
        with zipfile.ZipFile(
            buffer, "w", compression=zipfile.ZIP_STORED
        ) as archive:
            archive.writestr("actividad.gpx", b"<gpx>contenido</gpx>")
        damaged = buffer.getvalue().replace(b"contenido", b"contenidX")

        with self.assertRaises(UnsupportedActivityFile):
            parse_activity(damaged)


class ApiHardeningTests(APITestCase):
    def setUp(self) -> None:
        user = get_user_model().objects.create_user(username="jose")
        cast(APIClient, self.client).force_authenticate(user=user)

    def test_manual_route_rejects_json_list(self) -> None:
        response = cast(
            Response,
            self.client.post(
                reverse("route-manual"), [1, 2, 3], format="json"
            ),
        )

        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST
        )
        self.assertEqual(Route.objects.count(), 0)