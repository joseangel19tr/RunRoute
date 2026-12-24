from datetime import datetime, timezone

from django.test import SimpleTestCase

from routes.parsers.tcx import parse_tcx
from routes.stats import compute_stats

BASE_TIME = "2026-12-23T14:00:00Z"


def _point(
    time: str, latitude: float | None = None, extra: str = ""
) -> str:
    position = ""
    if latitude is not None:
        position = (
            "<Position>"
            f"<LatitudeDegrees>{latitude}</LatitudeDegrees>"
            "<LongitudeDegrees>-98.0</LongitudeDegrees>"
            "</Position>"
        )
    return (
        "<Trackpoint>"
        f"<Time>{time}</Time>"
        f"{position}"
        f"{extra}"
        "</Trackpoint>"
    )


def _tcx(laps: list[list[list[str]]], activities: int = 1) -> bytes:
    lap_xml = "".join(
        "<Lap>"
        + "".join(
            "<Track>" + "".join(track) + "</Track>" for track in lap
        )
        + "</Lap>"
        for lap in laps
    )
    activity = (
        '<Activity Sport="Running">'
        f"<Id>{BASE_TIME}</Id>"
        f"{lap_xml}"
        "<Creator><Name>Garmin Forerunner</Name></Creator>"
        "</Activity>"
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<TrainingCenterDatabase "
        'xmlns="http://www.garmin.com/xmlschemas/'
        'TrainingCenterDatabase/v2">'
        "<Activities>"
        + activity * activities
        + "</Activities>"
        "</TrainingCenterDatabase>"
    ).encode()


class TcxParserTests(SimpleTestCase):
    def test_parses_activity_and_points(self) -> None:
        content = _tcx(
            [
                [
                    [
                        _point(
                            BASE_TIME,
                            19.0,
                            "<AltitudeMeters>2100.0</AltitudeMeters>"
                            "<HeartRateBpm><Value>140</Value>"
                            "</HeartRateBpm>"
                            "<Cadence>80</Cadence>",
                        ),
                        _point(
                            "2026-12-23T14:00:30Z",
                            19.001,
                            "<AltitudeMeters>2105.0</AltitudeMeters>"
                            "<HeartRateBpm><Value>150</Value>"
                            "</HeartRateBpm>"
                            "<Cadence>81</Cadence>",
                        ),
                    ]
                ]
            ]
        )

        activity = parse_tcx(content)

        self.assertEqual(activity.title, "Actividad importada")
        self.assertEqual(activity.sport, "running")
        self.assertEqual(activity.source_format, "tcx")
        self.assertEqual(activity.creator, "Garmin Forerunner")
        self.assertEqual(len(activity.points), 2)

        first = activity.points[0]
        self.assertEqual(first.seq, 0)
        self.assertEqual(first.segment_index, 0)
        self.assertEqual(first.latitude, 19.0)
        self.assertEqual(first.longitude, -98.0)
        self.assertEqual(first.elevation_m, 2100.0)
        self.assertEqual(
            first.recorded_at,
            datetime(2026, 12, 23, 14, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(first.heart_rate, 140)
        self.assertEqual(first.cadence_raw, 80)

    def test_trackpoint_without_position_is_skipped(self) -> None:
        content = _tcx(
            [
                [
                    [
                        _point(BASE_TIME, 19.0),
                        _point("2026-12-23T14:00:30Z"),
                        _point("2026-12-23T14:01:00Z", 19.002),
                    ]
                ]
            ]
        )

        activity = parse_tcx(content)

        self.assertEqual(len(activity.points), 2)
        self.assertEqual([point.seq for point in activity.points], [0, 1])

    def test_lap_does_not_cut_but_extra_track_does(self) -> None:
        content = _tcx(
            [
                [[_point(BASE_TIME, 19.0)]],
                [
                    [_point("2026-12-23T14:00:30Z", 19.001)],
                    [_point("2026-12-23T14:01:00Z", 19.002)],
                ],
            ]
        )

        activity = parse_tcx(content)

        self.assertEqual(
            [point.segment_index for point in activity.points],
            [0, 0, 1],
        )

    def test_missing_data_is_none_and_run_cadence_is_used(self) -> None:
        content = _tcx(
            [
                [
                    [
                        _point(
                            BASE_TIME,
                            19.0,
                            "<Extensions><TPX>"
                            "<RunCadence>82</RunCadence>"
                            "</TPX></Extensions>",
                        ),
                        _point("2026-12-23T14:00:30Z", 19.001),
                    ]
                ]
            ]
        )

        activity = parse_tcx(content)

        self.assertIsNone(activity.points[0].elevation_m)
        self.assertIsNone(activity.points[0].heart_rate)
        self.assertEqual(activity.points[0].cadence_raw, 82)
        self.assertIsNone(activity.points[1].cadence_raw)

    def test_rejects_non_tcx_xml(self) -> None:
        with self.assertRaises(ValueError):
            parse_tcx(b"<gpx><trk></trk></gpx>")

    def test_rejects_activity_without_position(self) -> None:
        content = _tcx([[[_point(BASE_TIME)]]])

        with self.assertRaises(ValueError):
            parse_tcx(content)

    def test_rejects_out_of_range_coordinates(self) -> None:
        with self.assertRaises(ValueError):
            parse_tcx(_tcx([[[_point(BASE_TIME, 100.0)]]]))

        with self.assertRaises(ValueError):
            parse_tcx(_tcx([[[_point(BASE_TIME, float("nan"))]]]))

    def test_rejects_incomplete_position(self) -> None:
        content = _tcx(
            [
                [
                    [
                        "<Trackpoint>"
                        f"<Time>{BASE_TIME}</Time>"
                        "<Position>"
                        "<LatitudeDegrees>19.0</LatitudeDegrees>"
                        "</Position>"
                        "</Trackpoint>"
                    ]
                ]
            ]
        )

        with self.assertRaises(ValueError):
            parse_tcx(content)

    def test_rejects_multiple_activities(self) -> None:
        content = _tcx([[[_point(BASE_TIME, 19.0)]]], activities=2)

        with self.assertRaises(ValueError):
            parse_tcx(content)

    def test_huge_jump_is_ignored_by_stats(self) -> None:
        content = _tcx(
            [
                [
                    [
                        _point(BASE_TIME, 19.0),
                        _point("2026-12-23T14:00:30Z", 20.0),
                        _point("2026-12-23T14:01:00Z", 20.001),
                    ]
                ]
            ]
        )

        activity = parse_tcx(content)
        stats = compute_stats(activity.points)

        self.assertEqual(len(activity.points), 3)
        self.assertAlmostEqual(stats.distance_m, 111.2, delta=1.0)

    def test_rejects_xml_entity_attack(self) -> None:
        content = (
            b'<?xml version="1.0"?>'
            b"<!DOCTYPE TrainingCenterDatabase "
            b'[<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
            b"<TrainingCenterDatabase>&xxe;"
            b"</TrainingCenterDatabase>"
        )

        with self.assertRaises(ValueError):
            parse_tcx(content)