import hashlib
from collections.abc import Sequence
from datetime import timezone

from routes.canonical import ParsedPoint


def activity_fingerprint(points: Sequence[ParsedPoint]) -> str:
    digest = hashlib.sha256()
    digest.update(b"runroute-activity-v1\n")

    for point in points:
        if point.recorded_at is None:
            raise ValueError(
                "Una actividad importada necesita hora en cada punto"
            )

        recorded_at = point.recorded_at.astimezone(timezone.utc)
        line = (
            f"{point.segment_index}|"
            f"{point.latitude:.6f}|"
            f"{point.longitude:.6f}|"
            f"{recorded_at.isoformat()}\n"
        )
        digest.update(line.encode("ascii"))

    return digest.hexdigest()