from django.urls import include, path

urlpatterns = [
    path("health/", include("health.urls")),
    path("api/v1/", include("road_intelligence.api_urls")),
]
