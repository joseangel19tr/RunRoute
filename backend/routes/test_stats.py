from datetime import datetime, timedelta, timezone

from django.test import SimpleTestCase

from routes.canonical import ParsedPoint
from routes.stats import compute_stats

BASE_TIME = datetime(2026, 12, 17, 14, 0, tzinfo=timezone.utc)


def make_point(seq, seconds, elevation, heart_rate, segment=0):
    return ParsedPoint(
        seq=seq,
        segment_index=segment,
        latitude=19.0 + seq * 0.001,
        longitude=-98.0,
        elevation_m=elevation,
        recorded_at=BASE_TIME + timedelta(seconds=seconds),
        heart_rate=heart_rate,
        cadence_raw=80,
    )


class ComputeStatsTests(SimpleTestCase):
    def setUp(self):
        self.points = [
            make_point(0, 0, 2100.0, 140),
            make_point(1, 30, 2105.0, 150),
            make_point(2, 60, 2110.0, 160),
        ]

    def test_full_route_stats(self):
        stats = compute_stats(self.points)

        self.assertAlmostEqual(stats.distance_m, 222.4, delta=1.0)
        self.assertEqual(stats.duration_s, 60)
        self.assertEqual(stats.moving_duration_s, 60)
        self.assertEqual(stats.elevation_gain_m, 10.0)
        self.assertEqual(stats.elevation_loss_m, 0.0)
        self.assertEqual(stats.avg_hr, 145)
        self.assertEqual(stats.max_hr, 160)
        self.assertEqual(stats.avg_cadence_raw, 80)
        self.assertIsNotNone(stats.avg_pace_s_per_km)
        self.assertIsNotNone(stats.grade_adjusted_pace_s_per_km)
        assert stats.avg_pace_s_per_km is not None
        assert stats.grade_adjusted_pace_s_per_km is not None
        self.assertLess(
    stats.grade_adjusted_pace_s_per_km,
    stats.avg_pace_s_per_km,
)


    def test_trim_recalculates_only_selected_range(self):
        stats = compute_stats(self.points, trim_start=1, trim_end=2)

        self.assertAlmostEqual(stats.distance_m, 111.2, delta=1.0)
        self.assertEqual(stats.duration_s, 30)
        self.assertEqual(stats.avg_hr, 150)

    def test_pause_gap_does_not_add_distance(self):
        points = [
            make_point(0, 0, 2100.0, 140),
            make_point(1, 30, 2100.0, 145),
            make_point(2, 300, 2100.0, 120),
        ]

        stats = compute_stats(points)

        self.assertAlmostEqual(stats.distance_m, 111.2, delta=1.0)
        self.assertEqual(stats.duration_s, 300)
        self.assertEqual(stats.moving_duration_s, 30)

    def test_stopped_time_is_not_moving_time(self):
        points = [
            make_point(0, 0, 2100.0, 140),
            make_point(1, 30, 2100.0, 145),
            ParsedPoint(
                seq=2,
                segment_index=0,
                latitude=19.001,
                longitude=-98.0,
                elevation_m=2100.0,
                recorded_at=BASE_TIME + timedelta(seconds=90),
                heart_rate=120,
                cadence_raw=0,
            ),
        ]

        stats = compute_stats(points)

        self.assertAlmostEqual(stats.distance_m, 111.2, delta=1.0)
        self.assertEqual(stats.duration_s, 90)
        self.assertEqual(stats.moving_duration_s, 30)

    def test_gps_teleport_is_ignored(self):
        points = [
            make_point(0, 0, 2100.0, 140),
            make_point(1, 30, 2100.0, 145),
            ParsedPoint(
                seq=2,
                segment_index=0,
                latitude=19.05,
                longitude=-98.0,
                elevation_m=2100.0,
                recorded_at=BASE_TIME + timedelta(seconds=40),
                heart_rate=150,
                cadence_raw=80,
            ),
        ]

        stats = compute_stats(points)

        self.assertAlmostEqual(stats.distance_m, 111.2, delta=1.0)
        self.assertEqual(stats.moving_duration_s, 30)

    def test_invalid_trim_range_is_rejected(self):
        with self.assertRaises(ValueError):
            compute_stats(self.points, trim_start=5)
    def test_missing_elevation_is_unknown_not_zero(self):
     points = [
        make_point(0, 0, None, 140),
        make_point(1, 30, None, 150),
    ]

     stats = compute_stats(points)

     self.assertAlmostEqual(stats.distance_m, 111.2, delta=1.0)
     self.assertIsNone(stats.elevation_gain_m)
     self.assertIsNone(stats.elevation_loss_m)