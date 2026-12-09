"""Isi konten publik contoh di PWS (panduan, resep komunitas, listing Dead Drop).

Hanya berjalan bila PRODUCTION=True, jadi database tes dan database lokal tetap kosong.
Untuk lokal: python manage.py seed_public_content. Isi konten ada di main/demo_content.py.
"""
from django.conf import settings
from django.db import migrations


def seed(apps, schema_editor):
    if not getattr(settings, 'PRODUCTION', False):
        return
    from main.demo_content import seed_public_content

    seed_public_content(apps)


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('dead_drop', '0001_initial'),
        ('preservation_grimoire', '0001_initial'),
        ('recipe_alchemist', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
