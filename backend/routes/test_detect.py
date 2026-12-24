import io
import zipfile
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.test import SimpleTestCase
from garmin_fit_sdk import Encoder, Profile

from routes.parsers.detect import (
    UnsupportedActivityFile,
    parse_activity,
)

BASE_TIME = datetime(2026, 12, 23, 14, 0, tzinfo=timezone.utc)

GPX_CONTENT = b"""<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="Zepp"
     xmlns="http://www.topografix.com/GPX/1/1">
  <trk><name>Carrera</name><trkseg>
    <trkpt lat="19.0" lon="-98.0">
      <time>2026-12-23T14:00:00Z</time>
    </trkpt>
    <trkpt lat="19.001" lon="-98.0">
      <time>2026-12-23T14:00:30Z</time>
    </trkpt>
  </trkseg></trk>
</gpx>
"""

TCX_CONTENT = b"""<?xml version="1.0" encoding="UTF-8"?>
<TrainingCenterDatabase
    xmlns="http://www.garmin.com/xmlschemas/TrainingCenterDatabase/v2">
  <Activities>
    <Activity Sport="Running">
      <Id>2026-12-23T14:00:00Z</Id>
      <Lap><Track>
        <Trackpoint>
          <Time>2026-12-23T14:00:00Z</Time>
          <Position>
            <LatitudeDegrees>19.0</LatitudeDegrees>
            <LongitudeDegrees>-98.0</LongitudeDegrees>
          </Position>
        </Trackpoint>
        <Trackpoint>
          <Time>2026-12-23T14:00:30Z</Time>
          <Position>
            <LatitudeDegrees>19.001</LatitudeDegrees>
            <LongitudeDegrees>-98.0</LongitudeDegrees>
          </Position>
        </Trackpoint>
      </Track></Lap>
    </Activity>
  </Activities>
</TrainingCenterDatabase>
"""


def _semicircles(degrees: float) -> int:
    return round(degrees * (2**31) / 180)


def _fit_content() -> bytes:
    encoder = Encoder()
    encoder.on_mesg(
        Profile["mesg_num"]["FILE_ID"],
        {
            "manufacturer": "garmin",
            "type": "activity",
            "time_created": BASE_TIME,
        },
    )
    for seconds, latitude in ((0, 19.0), (30, 19.001)):
        encoder.on_mesg(
            Profile["mesg_num"]["RECORD"],
            {
                "timestamp": BASE_TIME + timedelta(seconds=seconds),
                "position_lat": _semicircles(latitude),
                "position_long": _semicircles(-98.0),
            },
        )
    return encoder.close()


def _zip_content(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


class DetectTests(SimpleTestCase):
    def test_detects_gpx_by_content(self) -> None:
        activity = parse_activity(GPX_CONTENT)

        self.assertEqual(activity.source_format, "gpx")
        self.assertEqual(len(activity.points), 2)

    def test_detects_tcx_by_content(self) -> None:
        activity = parse_activity(TCX_CONTENT)

        self.assertEqual(activity.source_format, "tcx")
        self.assertEqual(len(activity.points), 2)

    def test_detects_fit_by_content(self) -> None:
        activity = parse_activity(_fit_content())

        self.assertEqual(activity.source_format, "fit")
        self.assertEqual(len(activity.points), 2)

    def test_zip_with_one_activity_and_junk(self) -> None:
        content = _zip_content(
            {
                "actividad.gpx": GPX_CONTENT,
                "__MACOSX/._actividad.gpx": b"basura",
                "readme.txt": b"hola",
            }
        )

        activity = parse_activity(content)

        self.assertEqual(activity.source_format, "gpx")
        self.assertEqual(len(activity.points), 2)

    def test_rejects_empty_file(self) -> None:
        with self.assertRaises(UnsupportedActivityFile):
            parse_activity(b"")

    def test_rejects_html(self) -> None:
        with self.assertRaises(UnsupportedActivityFile):
            parse_activity(b"<html><body>hola</body></html>")

    def test_rejects_oversized_file(self) -> None:
        with patch("routes.parsers.detect.MAX_UPLOAD_BYTES", 10):
            with self.assertRaises(UnsupportedActivityFile):
                parse_activity(GPX_CONTENT)

    def test_rejects_zip_with_multiple_activities(self) -> None:
        content = _zip_content(
            {"uno.gpx": GPX_CONTENT, "dos.tcx": TCX_CONTENT}
        )

        with self.assertRaises(UnsupportedActivityFile):
            parse_activity(content)

    def test_rejects_nested_zip(self) -> None:
        inner = _zip_content({"actividad.gpx": GPX_CONTENT})
        content = _zip_content({"interno.zip": inner})

        with self.assertRaises(UnsupportedActivityFile):
            parse_activity(content)

    def test_rejects_zip_without_activity(self) -> None:
        content = _zip_content({"readme.txt": b"sin ruta"})

        with self.assertRaises(UnsupportedActivityFile):
            parse_activity(content)

    def test_rejects_zip_bomb_and_corrupt_fit(self) -> None:
        content = _zip_content({"actividad.gpx": GPX_CONTENT})
        with patch(
            "routes.parsers.detect.MAX_UNCOMPRESSED_BYTES", 10
        ):
            with self.assertRaises(UnsupportedActivityFile):
                parse_activity(content)

        corrupt_fit = b"\x0e\x10\x00\x00\x00\x00\x00\x00.FIT" + b"\x00" * 20
        with self.assertRaises(ValueError):
            parse_activity(corrupt_fit)