from datetime import date
from unittest import TestCase
from scheduling.services.matching import Employee as E, Shift as S, Requirement as R, Assignment as A, match

D = date(2026, 12, 7)


class MatchingTests(TestCase):
    def run_case(self, employees=None, shifts=None, requirements=None, assignments=(), **kwargs):
        return match(employees if employees is not None else [E(1, 'Ana', 40, {1: 4})],
            shifts or [S(1, D, 480, 720)], requirements or [R(1, 1, 1, 'Caja', 3, 1)], assignments, **kwargs)

    def test_level_and_missing_skill(self):
        self.assertEqual(self.run_case()['cobertura_global'], 100)
        result = self.run_case(employees=[E(1, 'Ana', 40, {1: 2})])
        self.assertEqual(result['brechas'][0]['causa_principal'], 'sin_nivel_suficiente')
        result = self.run_case(employees=[])
        self.assertEqual(result['brechas'][0]['causa_principal'], 'sin_empleados_con_habilidad')

    def test_overlap_and_contiguous(self):
        for start, expected in [(600, 50), (480, 50), (720, 100)]:
            result = self.run_case(shifts=[S(1, D, 480, 720), S(2, D, start, start + 240)],
                requirements=[R(1, 1, 1, 'Caja', 3, 1), R(2, 2, 1, 'Caja', 3, 1)])
            self.assertEqual(result['cobertura_global'], expected)
            if expected == 50:
                self.assertEqual(result['brechas'][0]['causa_principal'], 'traslape_horario')

    def test_weekly_limit_and_other_week(self):
        for day, expected in [(date(2026, 12, 8), 50), (date(2026, 12, 14), 100)]:
            result = self.run_case(employees=[E(1, 'Ana', 4, {1: 4})],
                shifts=[S(1, D, 480, 720), S(2, day, 480, 720)],
                requirements=[R(1, 1, 1, 'Caja', 3, 1), R(2, 2, 1, 'Caja', 3, 1)])
            self.assertEqual(result['cobertura_global'], expected)
            if expected == 50:
                self.assertEqual(result['brechas'][0]['causa_principal'], 'tope_horas')
            else:
                self.assertEqual(len(result['carga_por_empleado']), 2)

    def test_same_shift_once(self):
        result = self.run_case(employees=[E(1, 'Ana', 40, {1: 4, 2: 4})],
            requirements=[R(1, 1, 1, 'Caja', 3, 1), R(2, 1, 2, 'Cocina', 3, 1)])
        self.assertEqual(len(result['asignaciones']), 1)
        self.assertEqual(result['brechas'][0]['causa_principal'], 'ya_asignado_en_turno')

    def test_scarcity_avoids_gap(self):
        result = self.run_case(employees=[E(1, 'Multi', 40, {1: 5, 2: 5}), E(2, 'Caja', 40, {1: 3})],
            requirements=[R(1, 1, 1, 'Caja', 3, 1), R(2, 1, 2, 'Cocina', 3, 1)])
        self.assertEqual(result['cobertura_global'], 100)
        self.assertEqual([(a['empleado_id'], a['habilidad_id']) for a in result['asignaciones']], [(1, 2), (2, 1)])

    def test_score_and_determinism(self):
        employees = [E(3, 'C', 40, {1: 5}), E(2, 'B', 40, {1: 4}), E(1, 'A', 40, {1: 5})]
        first = self.run_case(employees=employees)
        self.assertEqual(first, self.run_case(employees=list(reversed(employees))))
        self.assertEqual(first['asignaciones'][0]['empleado_id'], 1)
        self.assertEqual(first['asignaciones'][0]['puntaje'], 1)

    def test_gap_aggregation_and_cause_priority(self):
        result = self.run_case(employees=[E(1, 'Ana', 1, {1: 1}), E(2, 'B', 1, {1: 5})],
            requirements=[R(1, 1, 1, 'Caja', 3, 3)])
        gap = result['brechas'][0]
        self.assertEqual(gap['faltantes'], 3)
        self.assertEqual(gap['causa_principal'], 'sin_nivel_suficiente')
        self.assertEqual(gap['detalle_causas'], {'sin_nivel_suficiente': 1, 'tope_horas': 1})

    def test_external_assignments_limit_target(self):
        result = self.run_case(employees=[E(1, 'Ana', 4, {1: 4})],
            shifts=[S(1, D, 480, 720), S(2, D, 720, 960)],
            requirements=[R(2, 2, 1, 'Caja', 3, 1)], assignments=[A(1, 1, 1)], target_ids={2})
        self.assertEqual(result['asignaciones'], [])
        self.assertEqual(result['brechas'][0]['causa_principal'], 'tope_horas')
        self.assertEqual(result['carga_por_empleado'][0]['horas_asignadas'], 4)

    def test_report_does_not_generate(self):
        result = self.run_case(generate=False)
        self.assertEqual(result['asignaciones'], [])
        self.assertEqual(result['brechas'][0]['causa_principal'], 'pendiente_asignacion')

    def test_iso_year_boundary(self):
        result = self.run_case(employees=[E(1, 'Ana', 4, {1: 4})],
            shifts=[S(1, date(2026, 12, 31), 480, 720), S(2, date(2027, 1, 1), 480, 720)],
            requirements=[R(1, 1, 1, 'Caja', 3, 1), R(2, 2, 1, 'Caja', 3, 1)])
        self.assertEqual(result['cobertura_global'], 50)
        self.assertEqual(result['carga_por_empleado'][0]['anio_iso'], 2026)

    def test_empty_input(self):
        self.assertEqual(match([], [], [])['cobertura_global'], 100)

    def test_load_affects_score_and_minutes_are_exact(self):
        result = self.run_case(employees=[E(1, 'A', 8, {1: 5}), E(2, 'B', 8, {1: 5})],
            shifts=[S(1, D, 480, 705), S(2, D, 705, 960)], requirements=[R(2, 2, 1, 'Caja', 3, 1)],
            assignments=[A(1, 1, 1)], target_ids={2})
        self.assertEqual(result['asignaciones'][0]['empleado_id'], 2)
        self.assertEqual([c['horas_asignadas'] for c in result['carga_por_empleado']], [3.75, 4.25])

    def test_input_order_and_existing_coverage(self):
        employees = [E(1, 'A', 40, {1: 4}), E(2, 'B', 40, {1: 5})]
        shifts = [S(1, D, 480, 720), S(2, D, 720, 960)]
        reqs = [R(1, 1, 1, 'Caja', 3, 1), R(2, 2, 1, 'Caja', 3, 1)]
        first = match(employees, shifts, reqs, [A(1, 1, 1)])
        self.assertEqual(first, match(list(reversed(employees)), list(reversed(shifts)), list(reversed(reqs)), [A(1, 1, 1)]))
        self.assertEqual(len(first['asignaciones']), 2)
