from django.db import migrations, models

SEED_ITEMS = [
    'Passport / valid ID',
    'Phone charger & power bank',
    'Sunscreen',
    'Light rain jacket',
    'Reusable water bottle',
    'Cash in small bills',
    'Flip-flops / sandals',
    'Basic first-aid kit',
    'Dry bag for electronics',
    'Insect repellent',
]


def seed_items(apps, schema_editor):
    """The ten items that used to be written into script.js, all Live."""
    PackingItem = apps.get_model('core', 'PackingItem')
    for label in SEED_ITEMS:
        PackingItem.objects.create(label=label, status='live')


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0004_traveltip'),
    ]

    operations = [
        migrations.CreateModel(
            name='PackingItem',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('label', models.CharField(max_length=80)),
                ('status', models.CharField(choices=[('live', 'Live'), ('draft', 'Draft')], default='draft', max_length=5)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'ordering': ['id'],
            },
        ),
        migrations.RunPython(seed_items, migrations.RunPython.noop),
    ]
