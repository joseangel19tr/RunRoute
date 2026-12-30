from rest_framework import serializers

from routes.models import Route, TrackPoint


class TrackPointSerializer(serializers.ModelSerializer):
    latitude = serializers.SerializerMethodField()
    longitude = serializers.SerializerMethodField()

    class Meta:
        model = TrackPoint
        fields = [
            "seq",
            "segment_index",
            "latitude",
            "longitude",
            "elevation_m",
            "recorded_at",
            "heart_rate",
            "cadence_raw",
        ]

    def get_latitude(self, point: TrackPoint) -> float:
        return point.geom.y

    def get_longitude(self, point: TrackPoint) -> float:
        return point.geom.x


class RouteSerializer(serializers.ModelSerializer):
    point_count = serializers.SerializerMethodField()
    duplicate = serializers.SerializerMethodField()

    class Meta:
        model = Route
        fields = [
            "id",
            "title",
            "sport",
            "source_format",
            "creator",
            "visibility",
            "started_at",
            "distance_m",
            "duration_s",
            "moving_duration_s",
            "elevation_gain_m",
            "elevation_loss_m",
            "avg_pace_s_per_km",
            "grade_adjusted_pace_s_per_km",
            "avg_hr",
            "max_hr",
            "avg_cadence_raw",
            "point_count",
            "duplicate",
            "created_at",
            
        ]

    def get_point_count(self, route: Route) -> int:
        annotated = getattr(route, "annotated_point_count", None)
        if annotated is not None:
            return int(annotated)
        return route.points.count()
    def get_duplicate(self, route: Route) -> bool:
        return bool(self.context.get("duplicate", False))


class RouteDetailSerializer(RouteSerializer):
    points = TrackPointSerializer(many=True, read_only=True)

    class Meta(RouteSerializer.Meta):
        fields = RouteSerializer.Meta.fields + ["points"]