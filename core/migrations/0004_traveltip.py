from django.db import migrations, models

SEED_TIPS = [
    ('Packing', 'Pack light, breathable layers, most island trips run warm and humid, but mountain towns like Baguio get cool at night.'),
    ('Booking', 'Book beachfront stays and domestic flights several weeks ahead during peak season, December through May fills up fast.'),
    ('Getting around', 'Rent a scooter for island roads or arrange a habal-habal, and always check swell or weather forecasts before heading out.'),
    ('Money & budget', "Carry small bills and coins, many local eateries, tricycles, and island stalls don't take cards or can't break large notes."),
    ('Connectivity', 'Signal gets spotty on smaller islands, download offline maps and let someone know your itinerary before you lose service.'),
    ('Safety', 'Keep a photo of your ID and travel documents saved on your phone, and check local weather advisories during typhoon season.'),
]


def seed_tips(apps, schema_editor):
    """The six tips that used to be written into app.html, all Live."""
    TravelTip = apps.get_model('core', 'TravelTip')
    for tag, text in SEED_TIPS:
        TravelTip.objects.create(tag=tag, text=text, status='live')


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0003_destination'),
    ]

    operations = [
        migrations.CreateModel(
            name='TravelTip',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('tag', models.CharField(max_length=40)),
                ('text', models.CharField(max_length=400)),
                ('status', models.CharField(choices=[('live', 'Live'), ('draft', 'Draft')], default='draft', max_length=5)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
            ],
            options={
                'ordering': ['id'],
            },
        ),
        migrations.RunPython(seed_tips, migrations.RunPython.noop),
    ]
