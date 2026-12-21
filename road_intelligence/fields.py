from django.db import models

class CITextField(models.CharField):
    """PostgreSQL CITEXT field for case-insensitive identity values."""

    def db_type(self, connection):
        if connection.vendor == "postgresql":
            return "citext"
        return super().db_type(connection)
