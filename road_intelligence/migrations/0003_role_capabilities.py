from django.db import migrations, models

class Migration(migrations.Migration):
    dependencies = [
        ("road_intelligence", "0002_remove_crashreport_import_batch_id_actorassertionjti_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="role",
            name="capabilities",
            field=models.JSONField(default=list),
        ),
    ]
