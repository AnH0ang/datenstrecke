from django.db import migrations, models


def folders_keep(apps, schema_editor):
    """The files of the projects that are there already stay where they are."""
    apps.get_model("projects", "Project").objects.update(named_folder=models.F("slug"))


class Migration(migrations.Migration):
    dependencies = [("projects", "0005_demo")]

    operations = [
        migrations.AddField(
            model_name="project", name="named_folder", field=models.CharField(blank=True, editable=False, max_length=64)
        ),
        migrations.RunPython(folders_keep, migrations.RunPython.noop),
    ]
