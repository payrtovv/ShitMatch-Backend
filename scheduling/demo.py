"""Fixed demonstration week: 7–13 December 2026. Never overwrites existing data."""
from datetime import date, time
from django.db import transaction
from .models import Empleado, Habilidad, EmpleadoHabilidad, Turno, RequisitoTurno


@transaction.atomic
def cargar_datos_demo(user):
    type(user).objects.select_for_update().get(pk=user.pk)
    if any(model.objects.filter(owner=user).exists() for model in (Empleado, Habilidad, Turno)):
        return False
    skills = {name: Habilidad.objects.create(owner=user, nombre=name)
              for name in ['Caja', 'Cocina', 'Seguridad', 'Medicina', 'Transporte', 'Soporte']}
    people = [
        ('Ana', 40, {'Caja': 5}), ('Bruno', 40, {'Caja': 4}),
        ('Carla', 40, {'Caja': 4, 'Cocina': 5}), ('Diego', 40, {'Caja': 3, 'Cocina': 4}),
        ('Elena', 40, {'Cocina': 5}), ('Fabio', 40, {'Cocina': 3}),
        ('Gabriela', 40, {'Seguridad': 3}), ('Hugo', 40, {'Medicina': 1}),
        ('Irene', 4, {'Transporte': 5}), ('Julia', 24, {'Caja': 2, 'Cocina': 3}),
    ]
    for name, hours, levels in people:
        employee = Empleado.objects.create(owner=user, nombre=name, max_horas_semana=hours)
        for skill, level in levels.items():
            EmpleadoHabilidad.objects.create(empleado=employee, habilidad=skills[skill], nivel=level)
    shifts = [
        (7, 8, 'Centro', [('Caja', 3, 2), ('Cocina', 3, 1)]),
        (8, 8, 'Centro', [('Caja', 3, 1), ('Cocina', 3, 1)]),
        (9, 8, 'Clínica', [('Medicina', 5, 1)]),
        (10, 8, 'Norte', [('Seguridad', 3, 1)]),
        (10, 9, 'Sur', [('Seguridad', 3, 1)]),
        (11, 8, 'Bodega', [('Transporte', 3, 1)]),
        (12, 8, 'Bodega', [('Transporte', 3, 1)]),
        (13, 8, 'Central', [('Soporte', 3, 1), ('Seguridad', 3, 2)]),
    ]
    for day, hour, site, requirements in shifts:
        shift = Turno.objects.create(owner=user, fecha=date(2026, 12, day), hora_inicio=time(hour),
                                     hora_fin=time(hour + 4), sede=site)
        for skill, level, count in requirements:
            RequisitoTurno.objects.create(turno=shift, habilidad=skills[skill], nivel_min=level, cantidad=count)
    return True
