import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('core', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='trip',
            name='destination_key',
            field=models.CharField(blank=True, max_length=40),
        ),
        migrations.AddField(
            model_name='trip',
            name='origin_name',
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.AddField(
            model_name='trip',
            name='origin_lat',
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='trip',
            name='origin_lng',
            field=models.FloatField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='trip',
            name='budget',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True),
        ),
        migrations.CreateModel(
            name='TravelerProfile',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('home_city', models.CharField(blank=True, max_length=80)),
                ('default_travelers', models.PositiveSmallIntegerField(default=1)),
                ('budget_limit', models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True)),
                ('pace', models.CharField(choices=[('relaxed', 'Relaxed'), ('balanced', 'Balanced'), ('packed', 'Packed')], default='balanced', max_length=10)),
                ('dietary', models.CharField(blank=True, max_length=200)),
                ('dietary_notes', models.CharField(blank=True, max_length=200)),
                ('interests', models.CharField(blank=True, max_length=200)),
                ('travel_notes', models.CharField(blank=True, max_length=300)),
                ('user', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='traveler_profile', to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name='ItineraryItem',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('day', models.DateField()),
                ('start_time', models.TimeField()),
                ('end_time', models.TimeField(blank=True, null=True)),
                ('title', models.CharField(max_length=120)),
                ('location_name', models.CharField(blank=True, max_length=120)),
                ('lat', models.FloatField(blank=True, null=True)),
                ('lng', models.FloatField(blank=True, null=True)),
                ('notes', models.CharField(blank=True, max_length=300)),
                ('trip', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='items', to='core.trip')),
            ],
            options={
                'ordering': ['day', 'start_time', 'id'],
            },
        ),
        migrations.CreateModel(
            name='Booking',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('kind', models.CharField(choices=[('flight', 'Flight'), ('hotel', 'Hotel'), ('car', 'Car rental'), ('tour', 'Local tour')], max_length=10)),
                ('title', models.CharField(max_length=120)),
                ('provider', models.CharField(blank=True, max_length=80)),
                ('confirmation', models.CharField(blank=True, max_length=60)),
                ('start_date', models.DateField()),
                ('start_time', models.TimeField(blank=True, null=True)),
                ('end_date', models.DateField(blank=True, null=True)),
                ('end_time', models.TimeField(blank=True, null=True)),
                ('cost', models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True)),
                ('url', models.URLField(blank=True, max_length=300)),
                ('notes', models.CharField(blank=True, max_length=300)),
                ('trip', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='bookings', to='core.trip')),
            ],
            options={
                'ordering': ['start_date', 'start_time', 'id'],
            },
        ),
        migrations.CreateModel(
            name='TripMember',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=60)),
                ('is_owner', models.BooleanField(default=False)),
                ('trip', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='members', to='core.trip')),
            ],
            options={
                'ordering': ['-is_owner', 'id'],
            },
        ),
        migrations.CreateModel(
            name='Expense',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('category', models.CharField(choices=[('lodging', 'Lodging'), ('food', 'Food'), ('transport', 'Transport'), ('activities', 'Activities'), ('other', 'Other')], default='other', max_length=12)),
                ('description', models.CharField(max_length=120)),
                ('estimated', models.DecimalField(decimal_places=2, default=0, max_digits=10)),
                ('actual', models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True)),
                ('date', models.DateField(blank=True, null=True)),
                ('paid_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='paid_expenses', to='core.tripmember')),
                ('split_with', models.ManyToManyField(blank=True, related_name='shared_expenses', to='core.tripmember')),
                ('trip', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='expenses', to='core.trip')),
            ],
            options={
                'ordering': ['-id'],
            },
        ),
    ]
