import uuid
from typing import cast

from django.contrib.auth import get_user_model
from rest_framework.response import Response
from rest_framework.test import APIClient, APITestCase

from routes.models import Route


class TrimAndShareTests(APITestCase):
    def setUp(self) -> None:
        user = get_user_model().objects.create_user(username="jose")
        cast(APIClient, self.client).force_authenticate(user=user)

    def _create_route(self) -> dict:
        response = cast(
            Response,
            self.client.post(
                "/api/routes/manual/",
                {
                    "title": "Ruta de prueba",
                    "coordinates": [
                        [19.000, -98.000],
                        [19.001, -98.000],
                        [19.002, -98.000],
                        [19.003, -98.000],
                    ],
                },
                format="json",
            ),
        )
        self.assertEqual(response.status_code, 201)
        return cast(dict, response.data)

    def _trim(self, route_id: str, payload: dict) -> Response:
        return cast(
            Response,
            self.client.patch(
                f"/api/routes/{route_id}/trim/",
                payload,
                format="json",
            ),
        )

    def test_trim_recalculates_stats(self):
        route = self._create_route()
        response = self._trim(
            route["id"], {"trim_start_seq": 1, "trim_end_seq": 2}
        )
        self.assertEqual(response.status_code, 200)
        data = cast(dict, response.data)
        self.assertEqual(data["trim_start_seq"], 1)
        self.assertEqual(data["trim_end_seq"], 2)
        self.assertAlmostEqual(data["distance_m"], 111.195, places=2)
        self.assertIsNone(data["duration_s"])

    def test_trim_is_reversible(self):
        route = self._create_route()
        self._trim(route["id"], {"trim_start_seq": 1, "trim_end_seq": 2})
        response = self._trim(
            route["id"], {"trim_start_seq": 0, "trim_end_seq": None}
        )
        self.assertEqual(response.status_code, 200)
        data = cast(dict, response.data)
        self.assertAlmostEqual(data["distance_m"], 333.585, places=2)
        self.assertIsNone(data["trim_end_seq"])

    def test_trim_out_of_range_is_rejected(self):
        route = self._create_route()
        for payload in (
            {"trim_start_seq": 2, "trim_end_seq": 1},
            {"trim_start_seq": 0, "trim_end_seq": 99},
            {"trim_start_seq": -1, "trim_end_seq": 2},
        ):
            response = self._trim(route["id"], payload)
            self.assertEqual(response.status_code, 400)
        saved = Route.objects.get(id=route["id"])
        self.assertEqual(saved.trim_start_seq, 0)
        self.assertIsNone(saved.trim_end_seq)

    def test_trim_rejects_non_integer_points(self):
        route = self._create_route()
        for payload in (
            {"trim_start_seq": 0.5, "trim_end_seq": 2},
            {"trim_start_seq": True, "trim_end_seq": 2},
            {"trim_start_seq": "1", "trim_end_seq": 2},
        ):
            response = self._trim(route["id"], payload)
            self.assertEqual(response.status_code, 400)

    def test_trim_needs_at_least_two_points(self):
        route = self._create_route()
        response = self._trim(
            route["id"], {"trim_start_seq": 2, "trim_end_seq": 2}
        )
        self.assertEqual(response.status_code, 400)

    def test_trim_unknown_route_is_404(self):
        response = self._trim(
            str(uuid.uuid4()),
            {"trim_start_seq": 0, "trim_end_seq": 1},
        )
        self.assertEqual(response.status_code, 404)

    def test_share_link_only_shows_trimmed_points(self):
        route = self._create_route()
        self._trim(route["id"], {"trim_start_seq": 1, "trim_end_seq": 2})

        share = cast(
            Response,
            self.client.post(f"/api/routes/{route['id']}/share/"),
        )
        self.assertEqual(share.status_code, 200)
        share_data = cast(dict, share.data)
        self.assertEqual(share_data["visibility"], "unlisted")
        token = share_data["share_token"]
        self.assertTrue(token)

        again = cast(
            Response,
            self.client.post(f"/api/routes/{route['id']}/share/"),
        )
        self.assertEqual(cast(dict, again.data)["share_token"], token)

        shared = cast(
            Response,
            self.client.get(f"/api/routes/shared/{token}/"),
        )
        self.assertEqual(shared.status_code, 200)
        data = cast(dict, shared.data)
        self.assertEqual(
            [point["seq"] for point in data["points"]], [1, 2]
        )
        self.assertEqual(data["point_count"], 2)
        self.assertNotIn("share_token", data)
        self.assertNotIn("creator", data)
        self.assertNotIn("owner", data)

    def test_revoke_share_kills_the_link(self):
        route = self._create_route()
        share = cast(
            Response,
            self.client.post(f"/api/routes/{route['id']}/share/"),
        )
        token = cast(dict, share.data)["share_token"]

        revoke = cast(
            Response,
            self.client.delete(f"/api/routes/{route['id']}/share/"),
        )
        self.assertEqual(revoke.status_code, 200)
        self.assertEqual(
            cast(dict, revoke.data)["visibility"], "private"
        )

        shared = cast(
            Response,
            self.client.get(f"/api/routes/shared/{token}/"),
        )
        self.assertEqual(shared.status_code, 404)

    def test_invented_token_and_private_route_are_404(self):
        route = self._create_route()
        invented = cast(
            Response,
            self.client.get("/api/routes/shared/token-inventado/"),
        )
        self.assertEqual(invented.status_code, 404)

        by_id = cast(
            Response,
            self.client.get(f"/api/routes/shared/{route['id']}/"),
        )
        self.assertEqual(by_id.status_code, 404)