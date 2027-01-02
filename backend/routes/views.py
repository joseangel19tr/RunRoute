from collections.abc import Mapping
from typing import cast
from uuid import UUID

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import UploadedFile
from django.db.models import Count
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from routes.models import Route
from routes.parsers.detect import parse_activity
from routes.serializers import (
    RouteDetailSerializer,
    RouteSerializer,
    SharedRouteSerializer,
)
from routes.services import (
    create_manual_route,
    revoke_share,
    save_activity_result,
    share_route,
    trim_route,
)

# Deuda explícita de la versión de pruebas: sin credenciales y con un
# dueño local fijo. Solo para correr en localhost. La sesión de API
# real lo reemplaza por JWT y permisos por dueño.
LOCAL_TEST_USERNAME = "local-test"


def _local_owner():
    user_model = get_user_model()
    owner, _created = user_model.objects.get_or_create(
        username=LOCAL_TEST_USERNAME
    )
    return owner


def _owned_route(route_id: UUID) -> Route:
    return get_object_or_404(
        Route,
        id=route_id,
        owner=_local_owner(),
    )


class _LocalTestView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]


class RouteImportView(_LocalTestView):
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request: Request) -> Response:
        files = cast(Mapping[str, UploadedFile], request.FILES)
        uploaded = files.get("file")
        if uploaded is None:
            return Response(
                {"detail": "Falta el archivo de la actividad."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            parsed = parse_activity(uploaded.read())
            result = save_activity_result(_local_owner(), parsed)
        except ValueError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = cast(
            dict[str, object],
            RouteSerializer(
                result.route,
                context={"duplicate": not result.created},
            ).data,
        )
        if not result.created:
            data["detail"] = (
                "Esta actividad ya fue importada previamente."
            )

        return Response(
            data,
            status=(
                status.HTTP_201_CREATED
                if result.created
                else status.HTTP_200_OK
            ),
        )


class RouteManualView(_LocalTestView):
    parser_classes = [JSONParser]

    def post(self, request: Request) -> Response:
        if not isinstance(request.data, dict):
            return Response(
                {
                    "detail": (
                        "Manda un título y coordenadas como "
                        "[[latitud, longitud], ...]."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = cast(Mapping[str, object], request.data)
        title = data.get("title", "")
        coordinates = data.get("coordinates")
        if not isinstance(title, str) or not _valid_coordinates(
            coordinates
        ):
            return Response(
                {
                    "detail": (
                        "Manda un título y coordenadas como "
                        "[[latitud, longitud], ...]."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            route = create_manual_route(
                _local_owner(),
                title,
                [
                    (float(lat), float(lon))
                    for lat, lon in cast(list, coordinates)
                ],
            )
        except ValueError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            RouteSerializer(route).data,
            status=status.HTTP_201_CREATED,
        )


def _valid_coordinates(coordinates: object) -> bool:
    if not isinstance(coordinates, list) or len(coordinates) < 2:
        return False
    return all(
        isinstance(pair, (list, tuple))
        and len(pair) == 2
        and all(
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            for value in pair
        )
        for pair in coordinates
    )


class RouteListView(_LocalTestView):
    def get(self, request: Request) -> Response:
        routes = (
            Route.objects.filter(owner=_local_owner())
            .annotate(annotated_point_count=Count("points"))
            .order_by("-created_at")
        )
        return Response(RouteSerializer(routes, many=True).data)


class RouteDetailView(_LocalTestView):
    def get(self, request: Request, route_id: UUID) -> Response:
        route = get_object_or_404(
            Route.objects.annotate(
                annotated_point_count=Count("points")
            ),
            id=route_id,
            owner=_local_owner(),
        )
        return Response(RouteDetailSerializer(route).data)


class RouteTrimView(_LocalTestView):
    parser_classes = [JSONParser]

    def patch(self, request: Request, route_id: UUID) -> Response:
        if not isinstance(request.data, dict):
            return Response(
                {"detail": "Manda trim_start_seq y trim_end_seq."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        data = cast(Mapping[str, object], request.data)
        trim_start = data.get("trim_start_seq")
        trim_end = data.get("trim_end_seq")

        if (
            not isinstance(trim_start, int)
            or isinstance(trim_start, bool)
            or (
                trim_end is not None
                and (
                    not isinstance(trim_end, int)
                    or isinstance(trim_end, bool)
                )
            )
        ):
            return Response(
                {
                    "detail": (
                        "trim_start_seq y trim_end_seq deben ser "
                        "números de punto enteros."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        route = _owned_route(route_id)
        try:
            route = trim_route(route, trim_start, trim_end)
        except ValueError as error:
            return Response(
                {"detail": str(error)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(RouteSerializer(route).data)


class RouteShareView(_LocalTestView):
    def post(self, request: Request, route_id: UUID) -> Response:
        route = share_route(_owned_route(route_id))
        return Response(
            {
                "visibility": route.visibility,
                "share_token": route.share_token,
                "share_path": f"/api/routes/shared/{route.share_token}/",
            }
        )

    def delete(self, request: Request, route_id: UUID) -> Response:
        route = revoke_share(_owned_route(route_id))
        return Response({"visibility": route.visibility})


class SharedRouteView(_LocalTestView):
    def get(self, request: Request, token: str) -> Response:
        route = get_object_or_404(
            Route,
            share_token=token,
            visibility=Route.Visibility.UNLISTED,
        )
        return Response(SharedRouteSerializer(route).data)