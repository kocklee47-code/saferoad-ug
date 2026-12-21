from django.urls import path

from .api_views import (
    CsrfTokenView, LoginView, LogoutView, MeView,
    ReportDetailView, ReportListView,
)

urlpatterns = [
    path("auth/csrf/", CsrfTokenView.as_view(), name="api-csrf"),
    path("auth/login/", LoginView.as_view(), name="api-login"),
    path("auth/logout/", LogoutView.as_view(), name="api-logout"),
    path("auth/me/", MeView.as_view(), name="api-me"),
    path("reports/", ReportListView.as_view(), name="api-reports"),
    path("reports/<uuid:report_id>/", ReportDetailView.as_view(), name="api-report-detail"),
]
