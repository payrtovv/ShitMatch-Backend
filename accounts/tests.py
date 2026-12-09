from django.contrib.auth.models import User
from rest_framework.test import APITestCase


class AuthTests(APITestCase):
    def test_register_validation(self):
        data = dict(username='ana', password='ComplexPass!982', password2='ComplexPass!982')
        response = self.client.post('/api/auth/register/', data)
        self.assertEqual(response.status_code, 201)
        self.assertIn('token', response.data)
        self.assertEqual(response.data['user']['username'], 'ana')
        self.assertEqual(self.client.post('/api/auth/register/', data).status_code, 400)
        data['username'] = 'other'
        data['password2'] = 'different'
        self.assertIn('password2', self.client.post('/api/auth/register/', data).data)
        data.update(password='123', password2='123')
        self.assertIn('password', self.client.post('/api/auth/register/', data).data)

    def test_login_logout_and_permissions(self):
        User.objects.create_user(username='ana', password='ComplexPass!982')
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 401)
        self.assertEqual(self.client.post('/api/auth/login/', {'username': 'ana', 'password': 'bad'}).status_code, 400)
        response = self.client.post('/api/auth/login/', {'username': 'ana', 'password': 'ComplexPass!982'})
        self.assertEqual(response.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION='Token ' + response.data['token'])
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 200)
        self.assertEqual(self.client.post('/api/auth/logout/').status_code, 204)
        self.assertEqual(self.client.get('/api/auth/me/').status_code, 401)
