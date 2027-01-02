from typing import cast

from django.contrib.auth import get_user_model
from rest_framework.response import Response
from rest_framework.test import APIClient, APITestCase

from routes.models import Route, TrackPoint

STRONG_PASSWORD = "RutaSegura2027!"


class AuthTests(APITestCase):
    def _register(self, username: str, password: str) -> Response:
        return cast(
            Response,
            self.client.post(
                "/api/auth/register/",
                {"username": username, "password": password},
                format="json",
            ),
        )

    def test_register_returns_tokens(self):
        response = self._register("jose", STRONG_PASSWORD)
        self.assertEqual(response.status_code, 201)
        data = cast(dict, response.data)
        self.assertEqual(data["username"], "jose")
        self.assertTrue(data["access"])
        self.assertTrue(data["refresh"])

    def test_register_rejects_duplicate_username(self):
        self._register("jose", STRONG_PASSWORD)
        response = self._register("JOSE", STRONG_PASSWORD)
        self.assertEqual(response.status_code, 400)

    def test_register_rejects_weak_password(self):
        response = self._register("jose", "12345678")
        self.assertEqual(response.status_code, 400)

    def test_login_and_refresh(self):
        self._register("jose", STRONG_PASSWORD)
        login = cast(
            Response,
            self.client.post(
                "/api/auth/login/",
                {"username": "jose", "password": STRONG_PASSWORD},
                format="json",
            ),
        )
        self.assertEqual(login.status_code, 200)
        refresh_token = cast(dict, login.data)["refresh"]

        refreshed = cast(
            Response,
            self.client.post(
                "/api/auth/refresh/",
                {"refresh": refresh_token},
                format="json",
            ),
        )
        self.assertEqual(refreshed.status_code, 200)
        self.assertTrue(cast(dict, refreshed.data)["access"])

    def test_login_rejects_wrong_password(self):
        self._register("jose", STRONG_PASSWORD)
        response = cast(
            Response,
            self.client.post(
                "/api/auth/login/",
                {"username": "jose", "password": "OtraClave2027!"},
                format="json",
            ),
        )
        self.assertEqual(response.status_code, 401)

    def test_unauthenticated_requests_are_401(self):
        for method, url in (
            ("get", "/api/routes/"),
            ("post", "/api/routes/manual/"),
            ("post", "/api/routes/import/"),
        ):
            response = cast(
                Response, getattr(self.client, method)(url)
            )
            self.assertEqual(response.status_code, 401)

    def test_invalid_token_is_401(self):
        cast(APIClient, self.client).credentials(
            HTTP_AUTHORIZATION="Bearer token-inventado"
        )
        response = cast(Response, self.client.get("/api/routes/"))
        self.assertEqual(response.status_code, 401)


class PermissionTests(APITestCase):
    def setUp(self) -> None:
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(username="jose")
        self.other = user_model.objects.create_user(username="otro")
        client = cast(APIClient, self.client)
        client.force_authenticate(user=self.owner)
        created = cast(
            Response,
            self.client.post(
                "/api/routes/manual/",
                {
                    "title": "Ruta privada",
                    "coordinates": [[19.0, -98.0], [19.001, -98.0]],
                },
                format="json",
            ),
        )
        self.route_id = cast(dict, created.data)["id"]

    def test_other_user_cannot_touch_the_route(self):
        client = cast(APIClient, self.client)
        client.force_authenticate(user=self.other)

        listing = cast(Response, self.client.get("/api/routes/"))
        self.assertEqual(cast(list, listing.data), [])

        detail = cast(
            Response, self.client.get(f"/api/routes/{self.route_id}/")
        )
        self.assertEqual(detail.status_code, 404)

        trim = cast(
            Response,
            self.client.patch(
                f"/api/routes/{self.route_id}/trim/",
                {"trim_start_seq": 0, "trim_end_seq": 1},
                format="json",
            ),
        )
        self.assertEqual(trim.status_code, 404)

        share = cast(
            Response,
            self.client.post(f"/api/routes/{self.route_id}/share/"),
        )
        self.assertEqual(share.status_code, 404)

        delete = cast(
            Response,
            self.client.delete(f"/api/routes/{self.route_id}/"),
        )
        self.assertEqual(delete.status_code, 404)
        self.assertTrue(Route.objects.filter(id=self.route_id).exists())

    def test_owner_delete_removes_route_and_points(self):
        response = cast(
            Response,
            self.client.delete(f"/api/routes/{self.route_id}/"),
        )
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Route.objects.filter(id=self.route_id).exists())
        self.assertEqual(TrackPoint.objects.count(), 0)

    def test_shared_link_works_without_account(self):
        share = cast(
            Response,
            self.client.post(f"/api/routes/{self.route_id}/share/"),
        )
        token = cast(dict, share.data)["share_token"]

        client = cast(APIClient, self.client)
        client.force_authenticate(user=None)
        shared = cast(
            Response,
            self.client.get(f"/api/routes/shared/{token}/"),
        )
        self.assertEqual(shared.status_code, 200)