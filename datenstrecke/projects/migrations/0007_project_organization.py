import django.db.models.deletion
from django.db import migrations, models


def projects_collect(apps, schema_editor):
    """An installation from before has one organisation, and everything is in it."""
    first = apps.get_model("organizations", "Organization").objects.create(slug="main", name="Main")
    apps.get_model("projects", "Project").objects.update(organization=first)


def field(**options):
    return models.ForeignKey(
        on_delete=django.db.models.deletion.PROTECT, related_name="projects", to="organizations.organization", **options
    )


class Migration(migrations.Migration):
    dependencies = [("organizations", "0001_initial"), ("projects", "0006_named_folder")]

    operations = [
        migrations.AddField(model_name="project", name="organization", field=field(null=True)),
        migrations.RunPython(projects_collect, migrations.RunPython.noop),
        # Postgres does not change a table with rows whose references it has not checked yet.
        migrations.RunSQL("SET CONSTRAINTS ALL IMMEDIATE", migrations.RunSQL.noop),
        migrations.AlterField(model_name="project", name="organization", field=field()),
    ]
