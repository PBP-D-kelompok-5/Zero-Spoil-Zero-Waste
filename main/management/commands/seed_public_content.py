"""Isi konten publik contoh (panduan Grimoire, resep komunitas, listing Dead Drop) ke database lokal.

    python manage.py seed_public_content

Di PWS konten yang sama diisi otomatis oleh migrasi main/0001_seed_public_content saat deploy.
Aman dijalankan berulang: konten yang sudah ada tidak digandakan.
"""
from django.core.management.base import BaseCommand

from main.demo_content import DEMO_USERS, seed_public_content


class Command(BaseCommand):
    help = 'Isi konten publik contoh untuk demo (Grimoire, Recipe Alchemist, Dead Drop).'

    def handle(self, *args, **options):
        created = seed_public_content()
        self.stdout.write(self.style.SUCCESS(
            f"Ditambahkan {created['guides']} panduan, {created['recipes']} resep komunitas, "
            f"dan {created['listings']} listing Dead Drop milik {len(DEMO_USERS)} akun demo_."
        ))
