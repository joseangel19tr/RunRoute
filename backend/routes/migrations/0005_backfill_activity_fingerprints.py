import hashlib
from datetime import timezone

from django.db import migrations


def _fingerprint(points):
    digest = hashlib.sha256()
    digest.update(b"runroute-activity-v1\n")

    for point in points:
        if point.recorded_at is None:
            return None

        recorded_at = point.recorded_at.astimezone(timezone.utc)
        line = (
            f"{point.segment_index}|"
            f"{point.geom.y:.6f}|"
            f"{point.geom.x:.6f}|"
            f"{recorded_at.isoformat()}\n"
        )
        digest.update(line.encode("ascii"))

    return digest.hexdigest()


def backfill_activity_fingerprints(apps, schema_editor):
    route_model = apps.get_model("routes", "Route")
    seen = set()

    routes = (
        route_model.objects.exclude(source_format="manual")
        .filter(activity_fingerprint__isnull=True)
        .order_by("created_at", "id")
    )

    for route in routes:
        points = route.points.order_by("seq")
        fingerprint = _fingerprint(points)
        if fingerprint is None:
            continue

        identity = (route.owner_id, fingerprint)
        if identity in seen:
            continue

        seen.add(identity)
        route.activity_fingerprint = fingerprint
        route.save(update_fields=["activity_fingerprint"])


class Migration(migrations.Migration):
    dependencies = [
        ("routes", "0004_route_activity_fingerprint_and_more"),
    ]

    operations = [
        migrations.RunPython(
            backfill_activity_fingerprints,
            migrations.RunPython.noop,
        ),
    ]