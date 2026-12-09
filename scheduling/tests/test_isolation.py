from datetime import date, time
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase
from scheduling.models import Empleado, Habilidad, EmpleadoHabilidad, Turno, RequisitoTurno, Asignacion


def dataset(user):
    e = Empleado.objects.create(owner=user, nombre='Ana', max_horas_semana=40)
    h = Habilidad.objects.create(owner=user, nombre='Caja')
    eh = EmpleadoHabilidad.objects.create(empleado=e, habilidad=h, nivel=4)
    t = Turno.objects.create(owner=user, fecha=date(2026, 12, 7), hora_inicio=time(8), hora_fin=time(12), sede='Centro')
    r = RequisitoTurno.objects.create(turno=t, habilidad=h, nivel_min=3, cantidad=2)
    a = Asignacion.objects.create(turno=t, empleado=e, habilidad=h)
    return dict(empleados=e, habilidades=h, **{'empleado-habilidades': eh}, turnos=t, requisitos=r, asignaciones=a)


class IsolationTests(APITestCase):
    def setUp(self):
        self.a = User.objects.create_user(username='a')
        self.b = User.objects.create_user(username='b')
        self.own, self.foreign = dataset(self.a), dataset(self.b)
        self.client.credentials(HTTP_AUTHORIZATION='Token ' + Token.objects.create(user=self.a).key)

    def test_lists_and_foreign_details(self):
        for route, obj in self.foreign.items():
            with self.subTest(route=route):
                response = self.client.get(f'/api/{route}/')
                self.assertEqual(response.status_code, 200)
                self.assertEqual([item['id'] for item in response.data], [self.own[route].pk])
                url = f'/api/{route}/{obj.pk}/'
                for method in ['get', 'put', 'patch', 'delete']:
                    response = getattr(self.client, method)(url)
                    self.assertEqual(response.status_code, 404, (route, method, response.data))

    def test_foreign_keys_create_and_update(self):
        payloads = {
            'empleado-habilidades': {'empleado': self.own['empleados'].pk, 'habilidad': self.own['habilidades'].pk, 'nivel': 4},
            'requisitos': {'turno': self.own['turnos'].pk, 'habilidad': self.own['habilidades'].pk, 'nivel_min': 3, 'cantidad': 1},
            'asignaciones': {'turno': self.own['turnos'].pk, 'empleado': self.own['empleados'].pk, 'habilidad': self.own['habilidades'].pk},
        }
        routes = {'empleado': 'empleados', 'turno': 'turnos', 'habilidad': 'habilidades'}
        for route, data in payloads.items():
            for field, foreign_route in routes.items():
                if field not in data:
                    continue
                bad = {**data, field: self.foreign[foreign_route].pk}
                for url, method in [(f'/api/{route}/', 'post'), (f'/api/{route}/{self.own[route].pk}/', 'patch')]:
                    response = getattr(self.client, method)(url, bad, format='json')
                    self.assertEqual(response.status_code, 400, response.data)
                    self.assertIn(field, response.data)

    def test_owner_is_rejected_and_automatically_assigned(self):
        for route, data in [('empleados', {'nombre': 'Nuevo', 'max_horas_semana': 30}),
                            ('habilidades', {'nombre': 'Nueva'}),
                            ('turnos', {'fecha': '2026-12-08', 'hora_inicio': '08:00', 'hora_fin': '09:00', 'sede': 'Norte'})]:
            response = self.client.post(f'/api/{route}/', {**data, 'owner': self.b.pk})
            self.assertEqual(response.status_code, 400)
            self.assertIn('owner', response.data)
            response = self.client.patch(f'/api/{route}/{self.own[route].pk}/', {'owner': self.b.pk})
            self.assertEqual(response.status_code, 400)
            response = self.client.post(f'/api/{route}/', data)
            self.assertEqual(response.status_code, 201, response.data)
            self.assertEqual(type(self.own[route]).objects.get(pk=response.data['id']).owner_id, self.a.pk)

    def test_unique_skill_per_owner(self):
        self.assertEqual(self.client.post('/api/habilidades/', {'nombre': 'Caja'}).status_code, 400)
        self.assertEqual(Habilidad.objects.filter(nombre='Caja').count(), 2)

    def test_protected_routes(self):
        self.client.credentials()
        for route in self.own:
            self.assertEqual(self.client.get(f'/api/{route}/').status_code, 401)

    def test_model_and_api_validation(self):
        response = self.client.patch(f'/api/turnos/{self.own["turnos"].pk}/', {'hora_fin': '07:00'})
        self.assertEqual(response.status_code, 400)
        self.assertIn('hora_fin', response.data)
        response = self.client.patch(f'/api/empleados/{self.own["empleados"].pk}/', {'max_horas_semana': 0})
        self.assertEqual(response.status_code, 400)
        with self.assertRaises(ValidationError):
            EmpleadoHabilidad.objects.create(empleado=self.own['empleados'], habilidad=self.foreign['habilidades'], nivel=3)
