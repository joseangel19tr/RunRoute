import uuid

from django.conf import settings
from django.contrib.gis.db import models


class Route(models.Model):
    class Visibility(models.TextChoices):
        PRIVATE = "private", "Privada"
        UNLISTED = "unlisted", "Con link"
        PUBLIC = "public", "Pública"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="routes",
    )
    title = models.CharField(max_length=200)
    sport = models.CharField(max_length=50, default="running")
    source_format = models.CharField(max_length=20, default="gpx")
    creator = models.CharField(max_length=100, blank=True, default="")
    activity_fingerprint = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        editable=False,
    )   
    visibility = models.CharField(
        max_length=20,
        choices=Visibility.choices,
        default=Visibility.PRIVATE,
    )
    share_token = models.CharField(max_length=64, unique=True, null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    trim_start_seq = models.PositiveIntegerField(default=0)
    trim_end_seq = models.PositiveIntegerField(null=True, blank=True)
    distance_m = models.FloatField(default=0)
    duration_s = models.PositiveIntegerField(null=True, blank=True)
    moving_duration_s = models.PositiveIntegerField(null=True, blank=True)
    elevation_gain_m = models.FloatField(null=True, blank=True)
    elevation_loss_m = models.FloatField(null=True, blank=True)
    avg_pace_s_per_km = models.FloatField(null=True, blank=True)
    grade_adjusted_pace_s_per_km = models.FloatField(null=True, blank=True)
    avg_hr = models.PositiveIntegerField(null=True, blank=True)
    max_hr = models.PositiveIntegerField(null=True, blank=True)
    avg_cadence_raw = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    points: models.Manager["TrackPoint"]

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(source_format="manual", started_at__isnull=True)
                    | (
                        ~models.Q(source_format="manual")
                        & models.Q(started_at__isnull=False)
                    )
                ),
                name="manual_routes_have_no_start_time",
            ),
            models.UniqueConstraint(
                fields=["owner", "activity_fingerprint"],
                condition=models.Q(
                    activity_fingerprint__isnull=False
                ),
                name="unique_activity_fingerprint_per_owner",
            ),
        ]

    def __str__(self):
        return self.title


class TrackPoint(models.Model):
    route = models.ForeignKey(
        Route,
        on_delete=models.CASCADE,
        related_name="points",
    )
    seq = models.PositiveIntegerField()
    segment_index = models.PositiveIntegerField(default=0)
    geom = models.PointField(srid=4326)
    elevation_m = models.FloatField(null=True, blank=True)
    recorded_at = models.DateTimeField(null=True, blank=True)
    heart_rate = models.PositiveIntegerField(null=True, blank=True)
    cadence_raw = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["seq"]
        constraints = [
            models.UniqueConstraint(
                fields=["route", "seq"],
                name="unique_point_seq_per_route",
            )
        ]

    def __str__(self):
        return f"{self.route.pk} #{self.seq}"
