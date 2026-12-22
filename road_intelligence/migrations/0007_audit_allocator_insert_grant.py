from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("road_intelligence", "0006_controlled_report_writes"),
    ]

    operations = [
        migrations.RunSQL(
            sql="GRANT INSERT ON public.audit_stream_allocator TO saferoad_writer_owner;",
            reverse_sql="REVOKE INSERT ON public.audit_stream_allocator FROM saferoad_writer_owner;",
        ),
    ]
