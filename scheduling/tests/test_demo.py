from io import StringIO
from django.contrib.auth.models import User
from django.core.management import call_command
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase
from scheduling.demo import cargar_datos_demo
from scheduling.models import Empleado, Habilidad, Turno, Asignacion


class DemoTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='ana')
        self.other = User.objects.create_user(username='other')
        cargar_datos_demo(self.other)
        self.client.credentials(HTTP_AUTHORIZATION='Token ' + Token.objects.create(user=self.user).key)

    def test_demo_and_repeat_isolated(self):
        counts = [model.objects.filter(owner=self.other).count() for model in (Empleado, Habilidad, Turno)]
        self.assertEqual(self.client.post('/api/demo/cargar/').status_code, 201)
        self.assertEqual(self.client.post('/api/demo/cargar/').status_code, 409)
        self.assertFalse(cargar_datos_demo(self.user))
        self.assertEqual([Empleado.objects.filter(owner=self.user).count(), Habilidad.objects.filter(owner=self.user).count(),
                          Turno.objects.filter(owner=self.user).count()], [10, 6, 8])
        self.assertEqual(counts, [model.objects.filter(owner=self.other).count() for model in (Empleado, Habilidad, Turno)])

    def test_generate_and_report_demo(self):
        cargar_datos_demo(self.user)
        response = self.client.post('/api/generar/', {}, format='json')
        self.assertEqual(response.status_code, 200)
        result = response.data
        self.assertGreaterEqual(sum(c['porcentaje'] == 100 for c in result['cobertura_por_turno']), 2)
        self.assertEqual({g['causa_principal'] for g in result['brechas']},
            {'sin_nivel_suficiente', 'traslape_horario', 'tope_horas', 'ya_asignado_en_turno', 'sin_empleados_con_habilidad'})
        self.assertEqual(result, self.client.post('/api/generar/', {}, format='json').data)
        count = Asignacion.objects.filter(turno__owner=self.user).count()
        report = self.client.get('/api/reporte/').data
        self.assertEqual(report['cobertura_global'], result['cobertura_global'])
        self.assertEqual(report['cobertura_por_turno'], result['cobertura_por_turno'])
        self.assertEqual(count, Asignacion.objects.filter(turno__owner=self.user).count())

    def test_partial_data_blocks_demo(self):
        Habilidad.objects.create(owner=self.user, nombre='Existente')
        self.assertEqual(self.client.post('/api/demo/cargar/').status_code, 409)
        self.assertEqual(Empleado.objects.filter(owner=self.user).count(), 0)

    def test_command_idempotent_and_password(self):
        call_command('seed_demo', stdout=StringIO())
        demo = User.objects.get(username='demo')
        self.assertTrue(demo.check_password('demo12345'))
        before = list(Empleado.objects.filter(owner=demo).values())
        call_command('seed_demo', stdout=StringIO())
        self.assertEqual(before, list(Empleado.objects.filter(owner=demo).values()))

    def test_demo_protected(self):
        self.client.credentials()
        self.assertEqual(self.client.post('/api/demo/cargar/').status_code, 401)
