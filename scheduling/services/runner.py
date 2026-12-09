"""Conecta los modelos de Django con el algoritmo puro de matching.py."""

from django.db import transaction

from scheduling.models import Asignacion, Empleado, RequisitoTurno, Turno

from .matching import Assignment, Employee, Requirement, Shift, match


def load(user):
    """Carga datos propios del usuario y los convierte en dataclasses."""
    # 1. Empleados y sus niveles por habilidad.
    employee_records = Empleado.objects.filter(owner=user).prefetch_related('habilidades')
    employees = []

    for employee in employee_records:
        skills = {
            relation.habilidad_id: relation.nivel
            for relation in employee.habilidades.all()
        }
        employees.append(Employee(
            id=employee.pk,
            nombre=employee.nombre,
            max_horas_semana=employee.max_horas_semana,
            skills=skills,
        ))

    # 2. Turnos: convertir HH:MM a minutos desde las 00:00.
    shifts = []

    for shift in Turno.objects.filter(owner=user):
        start_minutes = shift.hora_inicio.hour * 60 + shift.hora_inicio.minute
        end_minutes = shift.hora_fin.hour * 60 + shift.hora_fin.minute

        shifts.append(Shift(
            id=shift.pk,
            fecha=shift.fecha,
            inicio=start_minutes,
            fin=end_minutes,
        ))

    # 3. Requisitos de los turnos del usuario.
    requirement_records = (
        RequisitoTurno.objects
        .filter(turno__owner=user)
        .select_related('habilidad')
    )
    requirements = []

    for requirement in requirement_records:
        requirements.append(Requirement(
            id=requirement.pk,
            turno_id=requirement.turno_id,
            habilidad_id=requirement.habilidad_id,
            habilidad=requirement.habilidad.nombre,
            nivel_min=requirement.nivel_min,
            cantidad=requirement.cantidad,
        ))

    # 4. Asignaciones existentes, incluidas las de otras fechas del usuario.
    assignments = []

    for assignment in Asignacion.objects.filter(turno__owner=user):
        assignments.append(Assignment(
            turno_id=assignment.turno_id,
            empleado_id=assignment.empleado_id,
            habilidad_id=assignment.habilidad_id,
        ))

    return employees, shifts, requirements, assignments


def targets(shifts, fecha_desde=None, fecha_hasta=None):
    """Devuelve los IDs de los turnos dentro del rango inclusivo."""
    selected = set()

    for shift in shifts:
        if fecha_desde and shift.fecha < fecha_desde:
            continue

        if fecha_hasta and shift.fecha > fecha_hasta:
            continue

        selected.add(shift.id)

    return selected


@transaction.atomic
def generar(user, fecha_desde=None, fecha_hasta=None, reiniciar=True):
    """Genera y guarda asignaciones; si falla, se revierten los cambios."""
    # Bloqueo por usuario donde se admite. SQLite serializa las escrituras.
    type(user).objects.select_for_update().get(pk=user.pk)

    # 1. Cargar datos y seleccionar el rango que se va a generar.
    employees, shifts, requirements, assignments = load(user)
    selected = targets(shifts, fecha_desde, fecha_hasta)

    # 2. Reiniciar solo las asignaciones propias de ese rango.
    if reiniciar:
        Asignacion.objects.filter(
            turno__owner=user,
            turno_id__in=selected,
        ).delete()

        # Conservar las demás: sus horas y horarios también limitan candidatos.
        assignments = [
            assignment
            for assignment in assignments
            if assignment.turno_id not in selected
        ]

    # 3. Ejecutar el algoritmo en memoria, sin acceso al ORM desde el core.
    result = match(
        employees,
        shifts,
        requirements,
        assignments,
        target_ids=selected,
    )

    # 4. Preparar únicamente las asignaciones que todavía no están guardadas.
    existing = {
        (assignment.turno_id, assignment.empleado_id)
        for assignment in assignments
    }
    new_assignments = []

    for assignment in result['asignaciones']:
        pair = (assignment['turno_id'], assignment['empleado_id'])

        if pair in existing:
            continue

        new_assignments.append(Asignacion(
            turno_id=assignment['turno_id'],
            empleado_id=assignment['empleado_id'],
            habilidad_id=assignment['habilidad_id'],
        ))

    # El core comprueba elegibilidad; la base mantiene las restricciones únicas.
    Asignacion.objects.bulk_create(new_assignments)

    return result


@transaction.atomic
def reporte(user, fecha_desde=None, fecha_hasta=None):
    """Analiza las asignaciones actuales sin crear ni eliminar registros."""
    employees, shifts, requirements, assignments = load(user)
    selected = targets(shifts, fecha_desde, fecha_hasta)

    return match(
        employees,
        shifts,
        requirements,
        assignments,
        target_ids=selected,
        generate=False,
    )
