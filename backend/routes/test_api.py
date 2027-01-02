import uuid
from typing import cast

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APIClient, APITestCase


from routes.models import Route

GPX_CONTENT = b"""<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="Zepp"
     xmlns="http://www.topografix.com/GPX/1/1">
  <trk><name>Carrera de prueba</name><trkseg>
    <trkpt lat="19.0" lon="-98.0">
      <ele>2100.0</ele>
      <time>2026-12-23T14:00:00Z</time>
    </trkpt>
    <trkpt lat="19.001" lon="-98.0">
      <ele>2105.0</ele>
      <time>2026-12-23T14:00:30Z</time>
    </trkpt>
  </trkseg></trk>
</gpx>
"""


class RouteApiTests(APITestCase):
    def setUp(self) -> None:
        user= get_user_model().objects.create_user(username="jose")
        cast(APIClient, self.client).force_authenticate(user=user)
    def _post(self, url: str, data: object, format: str) -> Response:
        return cast(
            Response, self.client.post(url, data, format=format)
        )

    def _get(self, url: str) -> Response:
        return cast(Response, self.client.get(url))

    def test_import_gpx_creates_private_route(self) -> None:
        upload = SimpleUploadedFile(
            "carrera.gpx", GPX_CONTENT, content_type="application/gpx+xml"
        )

        response = self._post(
            reverse("route-import"), {"file": upload}, format="multipart"
        )
        data = cast(dict, response.data)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(data["source_format"], "gpx")
        self.assertEqual(data["visibility"], "private")
        self.assertEqual(data["point_count"], 2)
        self.assertAlmostEqual(data["distance_m"], 111.2, delta=1.0)
        self.assertEqual(Route.objects.count(), 1)

    def test_import_rejects_invalid_file(self) -> None:
        upload = SimpleUploadedFile(
            "foto.jpg", b"<html>no es una ruta</html>"
        )

        response = self._post(
            reverse("route-import"), {"file": upload}, format="multipart"
        )
        data = cast(dict, response.data)

        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST
        )
        self.assertIn("detail", data)
        self.assertEqual(Route.objects.count(), 0)

    def test_create_manual_route(self) -> None:
        response = self._post(
            reverse("route-manual"),
            {
                "title": "Ruta dibujada",
                "coordinates": [[19.0, -98.0], [19.001, -98.0]],
            },
            format="json",
        )
        data = cast(dict, response.data)

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(data["source_format"], "manual")
        self.assertIsNone(data["duration_s"])
        self.assertIsNone(data["elevation_gain_m"])
        self.assertAlmostEqual(data["distance_m"], 111.2, delta=1.0)

    def test_create_manual_route_rejects_bad_coordinates(self) -> None:
        response = self._post(
            reverse("route-manual"),
            {
                "title": "Mala",
                "coordinates": [[100.0, -98.0], [19.0, -98.0]],
            },
            format="json",
        )

        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST
        )

        response = self._post(
            reverse("route-manual"),
            {"title": "Mala", "coordinates": "no es una lista"},
            format="json",
        )

        self.assertEqual(
            response.status_code, status.HTTP_400_BAD_REQUEST
        )
        self.assertEqual(Route.objects.count(), 0)

    def test_list_and_detail(self) -> None:
        upload = SimpleUploadedFile("carrera.gpx", GPX_CONTENT)
        created = self._post(
            reverse("route-import"), {"file": upload}, format="multipart"
        )
        route_id = cast(dict, created.data)["id"]

        list_response = self._get(reverse("route-list"))
        self.assertEqual(list_response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(cast(list, list_response.data)), 1)

        detail_response = self._get(
            reverse("route-detail", args=[route_id])
        )
        self.assertEqual(detail_response.status_code, status.HTTP_200_OK)
        points = cast(
            list, cast(dict, detail_response.data)["points"]
        )
        self.assertEqual(len(points), 2)
        self.assertEqual(points[0]["latitude"], 19.0)
        self.assertEqual(points[0]["longitude"], -98.0)

    def test_detail_unknown_route_is_404(self) -> None:
        response = self._get(
            reverse("route-detail", args=[uuid.uuid4()])
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)