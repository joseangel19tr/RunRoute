from collections.abc import Mapping
from typing import cast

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
from routes.serializers import RouteDetailSerializer, RouteSerializer
from routes.services import create_manual_route, save_activity_result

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
    def get(self, request: Request, route_id: str) -> Response:
        route = get_object_or_404(
            Route.objects.annotate(
                annotated_point_count=Count("points")
            ),
            id=route_id,
            owner=_local_owner(),
        )
        return Response(RouteDetailSerializer(route).data)