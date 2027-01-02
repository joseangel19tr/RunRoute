from django.urls import path
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)

from routes.views import (
    RegisterView,
    RouteDetailView,
    RouteImportView,
    RouteListView,
    RouteManualView,
    RouteShareView,
    RouteTrimView,
    SharedRouteView,
)

urlpatterns = [
    path("auth/register/", RegisterView.as_view(), name="auth-register"),
    path("auth/login/", TokenObtainPairView.as_view(), name="auth-login"),
    path(
        "auth/refresh/",
        TokenRefreshView.as_view(),
        name="auth-refresh",
    ),
    path("routes/import/", RouteImportView.as_view(), name="route-import"),
    path("routes/manual/", RouteManualView.as_view(), name="route-manual"),
    path("routes/", RouteListView.as_view(), name="route-list"),
    path(
        "routes/shared/<str:token>/",
        SharedRouteView.as_view(),
        name="route-shared",
    ),
    path(
        "routes/<uuid:route_id>/trim/",
        RouteTrimView.as_view(),
        name="route-trim",
    ),
    path(
        "routes/<uuid:route_id>/share/",
        RouteShareView.as_view(),
        name="route-share",
    ),
    path(
        "routes/<uuid:route_id>/",
        RouteDetailView.as_view(),
        name="route-detail",
    ),
]