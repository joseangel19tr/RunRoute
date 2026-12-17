from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from .models import Route


class RouteDefaultsTests(TestCase):
    def test_new_route_is_private_and_untrimmed(self):
        user = get_user_model().objects.create_user(
            username="jose",
            password="test-password",
        )
        route = Route.objects.create(
            owner=user,
            title="Ruta de prueba",
            started_at=timezone.now(),
        )

        self.assertEqual(route.visibility, Route.Visibility.PRIVATE)
        self.assertEqual(route.trim_start_seq, 0)
        self.assertIsNone(route.trim_end_seq)
        self.assertIsNone(route.share_token)