from datetime import date, time
from unittest.mock import patch
from django.contrib.auth.models import User
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase
from scheduling.models import Asignacion, Empleado, Turno, RequisitoTurno
from scheduling.services.runner import generar
from .test_isolation import dataset


class RunnerTests(APITestCase):
    def setUp(self):
        self.a = User.objects.create_user(username='a')
        self.b = User.objects.create_user(username='b')
        self.own, self.foreign = dataset(self.a), dataset(self.b)
        self.client.credentials(HTTP_AUTHORIZATION='Token ' + Token.objects.create(user=self.a).key)

    def test_generate_and_report_isolated(self):
        foreign_before = list(Asignacion.objects.filter(turno__owner=self.b).values())
        response = self.client.post('/api/generar/', {'reiniciar': True}, format='json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual({a['empleado_id'] for a in response.data['asignaciones']}, {self.own['empleados'].pk})
        self.assertEqual(foreign_before, list(Asignacion.objects.filter(turno__owner=self.b).values()))
        report = self.client.get('/api/reporte/')
        self.assertEqual(report.status_code, 200)
        self.assertEqual({c['turno_id'] for c in report.data['cobertura_por_turno']}, {self.own['turnos'].pk})
        self.assertEqual({c['empleado_id'] for c in report.data['carga_por_empleado']}, {self.own['empleados'].pk})

    def test_range_and_no_duplicate(self):
        first = self.client.post('/api/generar/', {}, format='json').data
        second = self.client.post('/api/generar/', {}, format='json').data
        self.assertEqual(first, second)
        self.client.post('/api/generar/', {'reiniciar': False}, format='json')
        self.assertEqual(Asignacion.objects.filter(turno__owner=self.a).count(), 1)
        self.client.post('/api/generar/', {'fecha_desde': '2027-01-01'}, format='json')
        self.assertEqual(Asignacion.objects.filter(turno__owner=self.a).count(), 1)
        response = self.client.post('/api/generar/', {'fecha_desde': '2026-12-09', 'fecha_hasta': '2026-12-01'})
        self.assertEqual(response.status_code, 400)

    def test_rollback(self):
        before = list(Asignacion.objects.values())
        with patch('scheduling.services.runner.match', side_effect=RuntimeError('failure')):
            with self.assertRaises(RuntimeError):
                generar(self.a)
        self.assertEqual(before, list(Asignacion.objects.values()))

    def test_assignments_outside_range_still_count(self):
        employee = self.own['empleados']
        employee.max_horas_semana = 4
        employee.save()
        shift = Turno.objects.create(owner=self.a, fecha=date(2026, 12, 8), hora_inicio=time(8), hora_fin=time(12), sede='Norte')
        RequisitoTurno.objects.create(turno=shift, habilidad=self.own['habilidades'], nivel_min=3, cantidad=1)
        result = self.client.post('/api/generar/', {'fecha_desde': '2026-12-08', 'fecha_hasta': '2026-12-08'})
        self.assertEqual(result.data['brechas'][0]['causa_principal'], 'tope_horas')
        self.assertTrue(Asignacion.objects.filter(pk=self.own['asignaciones'].pk).exists())

    def test_generate_report_protected(self):
        self.client.credentials()
        self.assertEqual(self.client.post('/api/generar/').status_code, 401)
        self.assertEqual(self.client.get('/api/reporte/').status_code, 401)

    def test_manual_assignment_eligibility(self):
        Asignacion.objects.filter(turno__owner=self.a).delete()
        employee = Empleado.objects.get(pk=self.own['empleados'].pk)
        employee.max_horas_semana = 1
        employee.save()
        response = self.client.post('/api/asignaciones/', {'turno': self.own['turnos'].pk,
            'empleado': employee.pk, 'habilidad': self.own['habilidades'].pk})
        self.assertEqual(response.status_code, 400)
        self.assertIn('tope_horas', str(response.data))
