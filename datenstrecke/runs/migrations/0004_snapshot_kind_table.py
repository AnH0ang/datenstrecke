from django.db import migrations


def rename(before: str, after: str):
    def run(apps, schema_editor):
        apps.get_model("runs", "Snapshot").objects.filter(kind=before).update(kind=after)

    return run


class Migration(migrations.Migration):
    """Every node that holds data is a dataset now. One that holds rows has the kind `table`."""

    dependencies = [
        ("runs", "0003_execution_outputs"),
    ]

    operations = [
        migrations.RunPython(rename("dataset", "table"), rename("table", "dataset")),
    ]
