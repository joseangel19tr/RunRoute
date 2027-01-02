from django.urls import path

from routes.views import (
    RouteDetailView,
    RouteImportView,
    RouteListView,
    RouteManualView,
    RouteShareView,
    RouteTrimView,
    SharedRouteView,
)

urlpatterns = [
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