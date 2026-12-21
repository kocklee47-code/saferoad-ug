# Integrity utilities

The audit hash encoder implements only the R14-01 canonical event byte framing and SHA-256 calculation. It does not create or persist audit events, allocate stream sequences, enforce database immutability, or guarantee audit/outbox correspondence.

Those controls require the PostgreSQL schema, controlled write procedures, deferred constraints, independent audit destination and integration tests specified in D1 Revision 13 + Revision 14.

Run the vector tests with:

    python manage.py test integrity
