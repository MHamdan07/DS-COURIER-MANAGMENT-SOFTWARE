from django.db import migrations, models


def deactivate_completed_dispatches(apps, schema_editor):
    Dispatch = apps.get_model("operations", "Dispatch")
    Trip = apps.get_model("operations", "Trip")

    completed_dispatch_ids = Trip.objects.filter(
        status__in=["return_closed", "verified", "financially_closed"]
    ).values_list("dispatch_id", flat=True)

    Dispatch.objects.filter(
        models.Q(status__in=["cancelled", "replaced"])
        | models.Q(id__in=completed_dispatch_ids),
        is_active=True,
    ).update(is_active=False)


def reverse_deactivate(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("operations", "0004_alter_rrr_request_date"),
    ]

    operations = [
        migrations.RunPython(deactivate_completed_dispatches, reverse_deactivate),
    ]
