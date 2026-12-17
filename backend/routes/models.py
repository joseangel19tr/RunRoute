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
    source = models.CharField(max_length=50, default="zepp_gpx")
    visibility = models.CharField(
        max_length=20,
        choices=Visibility.choices,
        default=Visibility.PRIVATE,
    )
    share_token = models.CharField(max_length=64, unique=True, null=True, blank=True)
    started_at = models.DateTimeField()
    trim_start_seq = models.PositiveIntegerField(default=0)
    trim_end_seq = models.PositiveIntegerField(null=True, blank=True)
    distance_m = models.FloatField(default=0)
    duration_s = models.PositiveIntegerField(default=0)
    elevation_gain_m = models.FloatField(default=0)
    elevation_loss_m = models.FloatField(default=0)
    avg_hr = models.PositiveIntegerField(null=True, blank=True)
    max_hr = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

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
    recorded_at = models.DateTimeField()
    heart_rate = models.PositiveIntegerField(null=True, blank=True)
    cadence_raw = models.PositiveIntegerField(null=True, blank=True)
    route_id: uuid.UUID


    class Meta:
        ordering = ["seq"]
        constraints = [
            models.UniqueConstraint(
                fields=["route", "seq"],
                name="unique_point_seq_per_route",
            )
        ]
        indexes = [
            models.Index(fields=["route", "seq"]),
        ]

    def __str__(self):
        return f"{self.route_id} #{self.seq}"
