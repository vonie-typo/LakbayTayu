from django.db import migrations, models


def seed_destinations(apps, schema_editor):
    """Copy the starting list from core/destinations.py into the database (all Live, like before)."""
    from core.destinations import DESTINATIONS

    Destination = apps.get_model('core', 'Destination')
    for d in DESTINATIONS:
        Destination.objects.get_or_create(key=d['key'], defaults={
            'name': d['name'], 'place': d['place'], 'category': d['category'], 'status': 'live',
            'wiki': d.get('wiki', ''), 'lat': d['lat'], 'lng': d['lng'],
            'about': d.get('about', ''), 'chips': d.get('chips', []), 'tips': d.get('tips', ''),
            'home_label': d.get('home_label', ''), 'image': d.get('image', ''),
            'extra_images': d.get('extra_images', []), 'popular_rank': d.get('popular_rank'),
        })


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0002_planner'),
    ]

    operations = [
        migrations.CreateModel(
            name='Destination',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('key', models.SlugField(max_length=40, unique=True)),
                ('name', models.CharField(max_length=80)),
                ('place', models.CharField(max_length=80)),
                ('category', models.CharField(choices=[('beach', 'Beach'), ('mountain', 'Mountain'), ('surf', 'Surf'), ('island', 'Island'), ('heritage', 'Heritage'), ('nature', 'Nature'), ('city', 'City')], max_length=12)),
                ('status', models.CharField(choices=[('live', 'Live'), ('draft', 'Draft')], default='draft', max_length=5)),
                ('wiki', models.CharField(blank=True, max_length=120)),
                ('lat', models.FloatField()),
                ('lng', models.FloatField()),
                ('about', models.TextField(blank=True)),
                ('chips', models.JSONField(blank=True, default=list)),
                ('tips', models.TextField(blank=True)),
                ('home_label', models.CharField(blank=True, max_length=80)),
                ('image', models.CharField(blank=True, max_length=120)),
                ('extra_images', models.JSONField(blank=True, default=list)),
                ('popular_rank', models.PositiveSmallIntegerField(blank=True, null=True, unique=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'ordering': ['id'],
            },
        ),
        migrations.RunPython(seed_destinations, migrations.RunPython.noop),
    ]
