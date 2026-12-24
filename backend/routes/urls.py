from django.urls import path

from routes.views import (
    RouteDetailView,
    RouteImportView,
    RouteListView,
    RouteManualView,
)

urlpatterns = [
    path("routes/import/", RouteImportView.as_view(), name="route-import"),
    path("routes/manual/", RouteManualView.as_view(), name="route-manual"),
    path("routes/", RouteListView.as_view(), name="route-list"),
    path(
        "routes/<uuid:route_id>/",
        RouteDetailView.as_view(),
        name="route-detail",
    ),
]