"""Asigna empleados mediante greedy por escasez, sin depender de Django.

Recibe estructuras simples, trabaja en memoria y devuelve un resultado que
puede convertirse en JSON. No consulta la base de datos ni la fecha actual.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction


# Este orden también resuelve empates entre las causas de una brecha.
CAUSES = (
    'sin_nivel_suficiente',
    'traslape_horario',
    'tope_horas',
    'ya_asignado_en_turno',
)


# Estructuras de entrada: representan datos, sin operaciones de base de datos.

@dataclass(frozen=True)
class Employee:
    id: int
    nombre: str
    max_horas_semana: int
    skills: dict[int, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Shift:
    id: int
    fecha: date
    inicio: int  # Minutos desde las 00:00.
    fin: int

    @property
    def week(self):
        """Identifica la semana mediante el año ISO y el número de semana."""
        return tuple(self.fecha.isocalendar()[:2])

    @property
    def duration(self):
        """Duración del turno en minutos."""
        return self.fin - self.inicio


@dataclass(frozen=True)
class Requirement:
    id: int
    turno_id: int
    habilidad_id: int
    habilidad: str
    nivel_min: int
    cantidad: int


@dataclass(frozen=True)
class Assignment:
    turno_id: int
    empleado_id: int
    habilidad_id: int


class State:
    """Mantiene las asignaciones y la disponibilidad durante el cálculo."""

    def __init__(self, employees, shifts, assignments=()):
        self.employees = {employee.id: employee for employee in employees}
        self.shifts = {shift.id: shift for shift in shifts}
        self.assignments = []

        # Carga en minutos por (empleado, semana ISO).
        self.hours = defaultdict(int)

        # Turnos ocupados por empleado y parejas (empleado, turno) ya asignadas.
        self.busy = defaultdict(list)
        self.occupied = set()

        ordered_assignments = sorted(
            assignments,
            key=lambda assignment: (
                assignment.turno_id,
                assignment.empleado_id,
                assignment.habilidad_id,
            ),
        )

        for assignment in ordered_assignments:
            self.add(assignment)

    def add(self, assignment):
        """Registra una asignación y actualiza horas y horarios ocupados."""
        shift = self.shifts[assignment.turno_id]
        employee_id = assignment.empleado_id

        self.assignments.append(assignment)
        self.hours[employee_id, shift.week] += shift.duration
        self.busy[employee_id].append(shift)
        self.occupied.add((employee_id, shift.id))

    def reason(self, employee, requirement):
        """Devuelve la primera causa de descarte, o None si es elegible."""
        shift = self.shifts[requirement.turno_id]

        # 1. Debe alcanzar el nivel mínimo de la habilidad.
        level = employee.skills.get(requirement.habilidad_id, 0)
        if level < requirement.nivel_min:
            return CAUSES[0]

        # 2. No puede coincidir con otro turno en la misma fecha.
        # Si un turno termina justo cuando empieza el otro, no hay traslape.
        has_overlap = any(
            other.id != shift.id
            and other.fecha == shift.fecha
            and shift.inicio < other.fin
            and other.inicio < shift.fin
            for other in self.busy[employee.id]
        )
        if has_overlap:
            return CAUSES[1]

        # 3. La nueva carga no puede superar el límite de esa semana.
        assigned_minutes = self.hours[employee.id, shift.week]
        maximum_minutes = employee.max_horas_semana * 60

        if assigned_minutes + shift.duration > maximum_minutes:
            return CAUSES[2]

        # 4. Solo puede cubrir una plaza en este turno.
        if (employee.id, shift.id) in self.occupied:
            return CAUSES[3]

        return None

    def candidates(self, requirement):
        """Obtiene quienes tienen la habilidad y cumplen todas las reglas."""
        return [
            employee
            for employee in self.employees.values()
            if requirement.habilidad_id in employee.skills
            and self.reason(employee, requirement) is None
        ]

    def score(self, employee, requirement):
        """Pondera nivel (60 %) y capacidad semanal disponible (40 %)."""
        shift = self.shifts[requirement.turno_id]
        level = employee.skills[requirement.habilidad_id]
        assigned_minutes = self.hours[employee.id, shift.week]
        maximum_minutes = employee.max_horas_semana * 60

        # Fracciones exactas para comparar candidatos sin errores de redondeo.
        skill_score = Fraction(3, 5) * Fraction(level, 5)
        available_capacity = 1 - Fraction(assigned_minutes, maximum_minutes)
        capacity_score = Fraction(2, 5) * available_capacity

        return skill_score + capacity_score

    def gap(self, requirement, missing):
        """Explica las plazas faltantes y cuenta las causas de descarte."""
        skilled = [
            employee
            for employee in self.employees.values()
            if requirement.habilidad_id in employee.skills
        ]

        counts = Counter(self.reason(employee, requirement) for employee in skilled)
        available = counts.pop(None, 0)

        if not skilled:
            counts['sin_empleados_con_habilidad'] = 1
            primary = 'sin_empleados_con_habilidad'
        elif available:
            # En un reporte puede haber plazas vacías antes de generar.
            primary = 'pendiente_asignacion'
        else:
            # Mayor conteo primero; si empatan, se respeta el orden de CAUSES.
            primary = min(
                CAUSES,
                key=lambda cause: (-counts[cause], CAUSES.index(cause)),
            )

        cause_details = {
            cause: counts[cause]
            for cause in (*CAUSES, 'sin_empleados_con_habilidad')
            if counts[cause]
        }

        return {
            'turno_id': requirement.turno_id,
            'requisito_id': requirement.id,
            'habilidad': requirement.habilidad,
            'faltantes': missing,
            'causa_principal': primary,
            'detalle_causas': cause_details,
        }


# Cálculos auxiliares de cobertura.

def covered(state, requirement):
    """Cuenta las asignaciones que satisfacen el requisito actual."""
    matching_assignments = sum(
        assignment.turno_id == requirement.turno_id
        and assignment.habilidad_id == requirement.habilidad_id
        and state.employees[assignment.empleado_id].skills.get(
            assignment.habilidad_id, 0
        ) >= requirement.nivel_min
        for assignment in state.assignments
    )

    return min(requirement.cantidad, matching_assignments)


def percentage(part, total):
    """Sin requisitos pendientes de cubrir, la cobertura se considera 100 %."""
    return round(100 * part / total, 2) if total else 100.0


def match(
    employees,
    shifts,
    requirements,
    assignments=(),
    *,
    target_ids=None,
    generate=True,
):
    """Genera o reporta cobertura respetando todas las asignaciones recibidas.

    Los IDs y relaciones deben ser válidos; esa validación ocurre en el backend.
    Con generate=False, solo analiza y no crea asignaciones.
    """
    # 1. Preparar el estado y limitar los requisitos a los turnos consultados.
    state = State(employees, shifts, assignments)
    target_ids = set(state.shifts if target_ids is None else target_ids)
    requirements = sorted(
        (requirement for requirement in requirements if requirement.turno_id in target_ids),
        key=lambda requirement: requirement.id,
    )

    # Un requisito de cantidad 3 se convierte en tres plazas individuales.
    # Las plazas que ya están cubiertas no vuelven a procesarse.
    pending = [
        (requirement, unit)
        for requirement in requirements
        for unit in range(covered(state, requirement), requirement.cantidad)
    ]
    gaps = {}
    scores = {}

    def scarcity_order(choice):
        """Orden: escasez, fecha, hora, ID del requisito y número de plaza."""
        requirement, unit, candidates = choice
        shift = state.shifts[requirement.turno_id]

        return (
            len(candidates),
            shift.fecha,
            shift.inicio,
            requirement.id,
            unit,
        )

    # 2. Generar nuevas asignaciones o analizar las brechas existentes.
    if generate:
        while pending:
            # Recalcular candidatos: cada asignación cambia la disponibilidad.
            choices = [
                (requirement, unit, state.candidates(requirement))
                for requirement, unit in pending
            ]
            requirement, unit, candidates = min(choices, key=scarcity_order)
            pending.remove((requirement, unit))

            if not candidates:
                if requirement.id not in gaps:
                    gaps[requirement.id] = state.gap(requirement, 0)

                gaps[requirement.id]['faltantes'] += 1
                continue

            # Mayor puntaje primero; ante empate, menor ID de empleado.
            employee = min(
                candidates,
                key=lambda candidate: (
                    -state.score(candidate, requirement),
                    candidate.id,
                ),
            )
            assignment = Assignment(
                turno_id=requirement.turno_id,
                empleado_id=employee.id,
                habilidad_id=requirement.habilidad_id,
            )

            scores[assignment] = round(float(state.score(employee, requirement)), 6)
            state.add(assignment)
    else:
        for requirement in requirements:
            missing = requirement.cantidad - covered(state, requirement)

            if missing:
                gaps[requirement.id] = state.gap(requirement, missing)

    # 3. Preparar las asignaciones de salida y sus puntajes.
    output_assignments = []
    ordered_assignments = sorted(
        state.assignments,
        key=lambda assignment: (
            assignment.turno_id,
            assignment.empleado_id,
            assignment.habilidad_id,
        ),
    )

    for assignment in ordered_assignments:
        if assignment.turno_id not in target_ids:
            continue

        score = scores.get(assignment)

        if score is None:
            # Una asignación previa no tiene puntaje histórico guardado.
            # Se calcula con la carga actual, excluyendo su propia duración.
            employee = state.employees[assignment.empleado_id]
            shift = state.shifts[assignment.turno_id]
            level = employee.skills.get(assignment.habilidad_id, 0)
            previous_minutes = state.hours[employee.id, shift.week] - shift.duration
            maximum_minutes = employee.max_horas_semana * 60

            skill_score = Fraction(3, 5) * Fraction(level, 5)
            available_capacity = 1 - Fraction(previous_minutes, maximum_minutes)
            score = round(float(skill_score + Fraction(2, 5) * available_capacity), 6)

        output_assignments.append({
            'turno_id': assignment.turno_id,
            'empleado_id': assignment.empleado_id,
            'habilidad_id': assignment.habilidad_id,
            'puntaje': score,
        })

    # 4. Calcular cuántas plazas están cubiertas en cada turno.
    coverage = []
    selected_shifts = sorted(
        (shift for shift in shifts if shift.id in target_ids),
        key=lambda shift: (shift.fecha, shift.inicio, shift.id),
    )

    for shift in selected_shifts:
        shift_requirements = [
            requirement
            for requirement in requirements
            if requirement.turno_id == shift.id
        ]
        required_count = sum(requirement.cantidad for requirement in shift_requirements)
        covered_count = sum(covered(state, requirement) for requirement in shift_requirements)

        coverage.append({
            'turno_id': shift.id,
            'requeridos': required_count,
            'cubiertos': covered_count,
            'porcentaje': percentage(covered_count, required_count),
        })

    # 5. Calcular la carga de cada empleado por semana ISO.
    # Incluye asignaciones de esa semana aunque estén fuera del rango consultado.
    weeks = sorted({state.shifts[shift_id].week for shift_id in target_ids})
    loads = []

    for week in weeks:
        for employee in sorted(employees, key=lambda employee: employee.id):
            assigned_minutes = state.hours[employee.id, week]

            loads.append({
                'empleado_id': employee.id,
                'anio_iso': week[0],
                'semana_iso': week[1],
                'horas_asignadas': round(assigned_minutes / 60, 4),
                'max_horas_semana': employee.max_horas_semana,
                'porcentaje': percentage(
                    assigned_minutes,
                    employee.max_horas_semana * 60,
                ),
            })

    # 6. Devolver el resultado que recibirán el runner y la API.
    total_covered = sum(item['cubiertos'] for item in coverage)
    total_required = sum(item['requeridos'] for item in coverage)

    return {
        'asignaciones': output_assignments,
        'brechas': [gaps[key] for key in sorted(gaps)],
        'cobertura_por_turno': coverage,
        'carga_por_empleado': loads,
        'cobertura_global': percentage(total_covered, total_required),
    }
