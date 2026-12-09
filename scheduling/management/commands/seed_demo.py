from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from scheduling.demo import cargar_datos_demo


class Command(BaseCommand):
    help = 'Crea demo/demo12345 y carga el dataset si el usuario está vacío.'

    @transaction.atomic
    def handle(self, *args, **options):
        user, created = User.objects.get_or_create(username='demo')
        if created:
            user.set_password('demo12345')
            user.save()
        loaded = cargar_datos_demo(user)
        self.stdout.write(self.style.SUCCESS('Demo cargada.' if loaded else 'El usuario ya tiene datos; no se modificó nada.'))
