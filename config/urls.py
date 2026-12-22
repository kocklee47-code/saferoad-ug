from django.urls import include, path
from django.views.generic import TemplateView

urlpatterns = [
    path("", TemplateView.as_view(template_name="saferoad/index.html"), name="app-home"),
    path("health/", include("health.urls")),
    path("api/v1/", include("road_intelligence.api_urls")),
]
