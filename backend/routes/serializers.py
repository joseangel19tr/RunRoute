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
            "trim_start_seq",
            "trim_end_seq",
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


class SharedRouteSerializer(serializers.ModelSerializer):
    point_count = serializers.SerializerMethodField()
    points = serializers.SerializerMethodField()

    class Meta:
        model = Route
        fields = [
            "id",
            "title",
            "sport",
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
            "points",
        ]

    def _visible_points(self, route: Route):
        points = route.points.filter(seq__gte=route.trim_start_seq)
        if route.trim_end_seq is not None:
            points = points.filter(seq__lte=route.trim_end_seq)
        return points.order_by("seq")

    def get_point_count(self, route: Route) -> int:
        return self._visible_points(route).count()

    def get_points(self, route: Route):
        return TrackPointSerializer(
            self._visible_points(route), many=True
        ).data