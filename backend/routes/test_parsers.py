from datetime import datetime, timezone

from django.test import SimpleTestCase

from routes.parsers.gpx import parse_gpx

SAMPLE_GPX = b"""<?xml version="1.0" encoding="UTF-8"?>
<gpx creator="Zepp" version="1.1"
     xmlns="http://www.topografix.com/GPX/1/1"
     xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1">
  <trk>
    <name>Carrera de prueba</name>
    <type>running</type>
    <trkseg>
      <trkpt lat="19.000000" lon="-98.000000">
        <ele>2100.5</ele>
        <time>2026-12-17T14:00:00Z</time>
        <extensions>
          <gpxtpx:TrackPointExtension>
            <gpxtpx:hr>140</gpxtpx:hr>
            <gpxtpx:cad>80</gpxtpx:cad>
          </gpxtpx:TrackPointExtension>
        </extensions>
      </trkpt>
    </trkseg>
    <trkseg>
      <trkpt lat="19.001000" lon="-98.001000">
        <time>2026-12-17T14:01:00Z</time>
      </trkpt>
    </trkseg>
  </trk>
</gpx>
"""


class GpxParserTests(SimpleTestCase):
    def test_parses_activity_and_points(self):
        activity = parse_gpx(SAMPLE_GPX)

        self.assertEqual(activity.title, "Carrera de prueba")
        self.assertEqual(activity.sport, "running")
        self.assertEqual(activity.source_format, "gpx")
        self.assertEqual(activity.creator, "Zepp")
        self.assertEqual(len(activity.points), 2)

        first = activity.points[0]
        self.assertEqual(first.seq, 0)
        self.assertEqual(first.segment_index, 0)
        self.assertEqual(first.latitude, 19.0)
        self.assertEqual(first.longitude, -98.0)
        self.assertEqual(first.elevation_m, 2100.5)
        self.assertEqual(
            first.recorded_at,
            datetime(2026, 12, 17, 14, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(first.heart_rate, 140)
        self.assertEqual(first.cadence_raw, 80)

    def test_second_segment_and_missing_data(self):
        activity = parse_gpx(SAMPLE_GPX)

        second = activity.points[1]
        self.assertEqual(second.seq, 1)
        self.assertEqual(second.segment_index, 1)
        self.assertIsNone(second.elevation_m)
        self.assertIsNone(second.heart_rate)
        self.assertIsNone(second.cadence_raw)

    def test_rejects_non_gpx_content(self):
        with self.assertRaises(ValueError):
            parse_gpx(b"<html><body>hola</body></html>")

    def test_rejects_out_of_range_coordinates(self):
        invalid = SAMPLE_GPX.replace(b'lat="19.000000"', b'lat="190.000000"')
        with self.assertRaises(ValueError):
            parse_gpx(invalid)