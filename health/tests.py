from django.db import connection
from django.test import TestCase
from rest_framework.test import APIClient

class HealthEndpointTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with connection.cursor() as cursor:
            cursor.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    def setUp(self):
        self.client = APIClient()

    def test_liveness_does_not_require_database_payload(self):
        response = self.client.get("/health/live/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "alive"})

    def test_readiness_requires_postgresql_and_postgis(self):
        response = self.client.get("/health/ready/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "status": "ready",
            "database": "ok",
            "spatial_extension": "ok",
            "cache": "ok",
        })
