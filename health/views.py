from django.db import connection, DatabaseError
from django.core.cache import cache
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

class LiveView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"status": "alive"})

class ReadyView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                database_ok = cursor.fetchone()[0] == 1
                cursor.execute("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'postgis')")
                postgis_ok = cursor.fetchone()[0]
            cache.set("saferoad:health:ready", "ok", timeout=5)
            cache_ok = cache.get("saferoad:health:ready") == "ok"
        except Exception:
            return Response({"status": "not_ready"}, status=503)

        if not database_ok or not postgis_ok or not cache_ok:
            return Response({"status": "not_ready"}, status=503)
        return Response({"status": "ready", "database": "ok", "spatial_extension": "ok", "cache": "ok"})
