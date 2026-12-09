from datetime import date, time

from django.contrib.auth.models import User
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from scheduling.models import Habilidad, RequisitoTurno, Turno


class ReporteHabilidadesTests(APITestCase):
    url = '/api/reporte-habilidades/'

    def setUp(self):
        self.user = User.objects.create_user(username='ana')
        other = User.objects.create_user(username='otro')
        self.client.credentials(
            HTTP_AUTHORIZATION='Token ' + Token.objects.create(user=self.user).key,
        )

        self.requirements = []
        for user in (self.user, other):
            skill = Habilidad.objects.create(owner=user, nombre='Caja')

            for day in (7, 8, 9):
                shift = Turno.objects.create(
                    owner=user,
                    fecha=date(2026, 12, day),
                    hora_inicio=time(8),
                    hora_fin=time(12),
                    sede='Centro',
                )
                requirement = RequisitoTurno.objects.create(
                    turno=shift,
                    habilidad=skill,
                    nivel_min=day - 5,
                    cantidad=day - 5,
                )

                if user == self.user:
                    self.requirements.append(requirement)

    def test_inclusive_range_groups_only_own_requirements(self):
        response = self.client.get(self.url, {
            'fecha_desde': '2026-12-07',
            'fecha_hasta': '2026-12-08',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [{
            'habilidad': self.requirements[0].habilidad_id,
            'habilidad_nombre': 'Caja',
            'repeticiones': 2,
            'cantidad_total': 5,
        }])

    def test_optional_dates_and_empty_range(self):
        cases = [
            ({}, self.requirements),
            ({'fecha_desde': '2026-12-08'}, self.requirements[1:]),
            ({'fecha_hasta': '2026-12-08'}, self.requirements[:2]),
            ({'fecha_desde': '2027-01-01'}, []),
        ]

        for params, expected in cases:
            with self.subTest(params=params):
                response = self.client.get(self.url, params)
                self.assertEqual(response.status_code, 200)
                if not expected:
                    self.assertEqual(response.data, [])
                else:
                    self.assertEqual(response.data, [{
                        'habilidad': self.requirements[0].habilidad_id,
                        'habilidad_nombre': 'Caja',
                        'repeticiones': len(expected),
                        'cantidad_total': sum(item.cantidad for item in expected),
                    }])

    def test_distinct_skills_are_grouped_separately(self):
        skill = Habilidad.objects.create(owner=self.user, nombre='Cocina')
        Habilidad.objects.create(owner=self.user, nombre='No solicitada')
        RequisitoTurno.objects.create(
            turno=self.requirements[0].turno,
            habilidad=skill,
            nivel_min=3,
            cantidad=5,
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, [
            {
                'habilidad': self.requirements[0].habilidad_id,
                'habilidad_nombre': 'Caja',
                'repeticiones': 3,
                'cantidad_total': 9,
            },
            {
                'habilidad': skill.pk,
                'habilidad_nombre': 'Cocina',
                'repeticiones': 1,
                'cantidad_total': 5,
            },
        ])

    def test_invalid_dates_return_field_errors(self):
        response = self.client.get(self.url, {'fecha_desde': 'invalid'})
        self.assertEqual(response.status_code, 400)
        self.assertIn('fecha_desde', response.data)

        response = self.client.get(self.url, {
            'fecha_desde': '2026-12-09',
            'fecha_hasta': '2026-12-07',
        })
        self.assertEqual(response.status_code, 400)
        self.assertIn('fecha_hasta', response.data)

    def test_authentication_is_required(self):
        self.client.credentials()
        self.assertEqual(self.client.get(self.url).status_code, 401)

        self.client.credentials(HTTP_AUTHORIZATION='Token invalid')
        self.assertEqual(self.client.get(self.url).status_code, 401)
