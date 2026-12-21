from django.db import connection, DatabaseError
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
        except DatabaseError:
            return Response({"status": "not_ready"}, status=503)

        if not database_ok or not postgis_ok:
            return Response({"status": "not_ready"}, status=503)
        return Response({"status": "ready", "database": "ok", "spatial_extension": "ok"})
