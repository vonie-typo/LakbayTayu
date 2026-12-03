# Adds Destination.costs and fills it with the typical costs in core/costs.py (estimates in pesos).

from django.db import migrations, models


def add_costs(apps, schema_editor):
    from core.costs import COSTS
    Destination = apps.get_model('core', 'Destination')
    for dest in Destination.objects.filter(key__in=COSTS.keys()):
        if not dest.costs:                      # never overwrite costs an admin already set
            dest.costs = COSTS[dest.key]
            dest.save(update_fields=['costs'])


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0007_destination_spots'),
    ]

    operations = [
        migrations.AddField(
            model_name='destination',
            name='costs',
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.RunPython(add_costs, migrations.RunPython.noop),
    ]
