"""Comprueba la configuración de despliegue en procesos con entornos aislados."""

import json
import os
from pathlib import Path
import subprocess
import sys

from django.test import SimpleTestCase


class DeploymentSettingsTests(SimpleTestCase):
    def settings_process(self, **variables):
        env = os.environ.copy()
        for key in (
            'DEBUG', 'SECRET_KEY', 'ALLOWED_HOSTS', 'CORS_ALLOWED_ORIGINS',
            'SQLITE_PATH', 'RENDER', 'RENDER_EXTERNAL_HOSTNAME',
        ):
            env.pop(key, None)
        env.update(variables)

        code = '''
import json
from config import settings
print(json.dumps({
    'debug': settings.DEBUG,
    'hosts': settings.ALLOWED_HOSTS,
    'origins': settings.CORS_ALLOWED_ORIGINS,
    'database': str(settings.DATABASES['default']['NAME']),
    'proxy': getattr(settings, 'SECURE_PROXY_SSL_HEADER', None),
    'https': settings.SECURE_SSL_REDIRECT,
    'session_secure': settings.SESSION_COOKIE_SECURE,
    'csrf_secure': settings.CSRF_COOKIE_SECURE,
}))
'''
        return subprocess.run(
            [sys.executable, '-c', code],
            cwd=Path(__file__).resolve().parent.parent,
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )

    def read_settings(self, **variables):
        result = self.settings_process(**variables)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_local_defaults_keep_development_working(self):
        settings = self.read_settings()

        self.assertTrue(settings['debug'])
        self.assertIn('localhost', settings['hosts'])
        self.assertTrue(settings['database'].endswith('db.sqlite3'))
        self.assertFalse(settings['https'])
        self.assertIsNone(settings['proxy'])

    def test_render_uses_https_and_exact_assigned_hostname(self):
        settings = self.read_settings(
            RENDER='true',
            RENDER_EXTERNAL_HOSTNAME='shiftmatch-example.onrender.com',
            SECRET_KEY='test-secret',
            SQLITE_PATH='/var/data/db.sqlite3',
        )

        self.assertFalse(settings['debug'])
        self.assertEqual(settings['database'], '/var/data/db.sqlite3')
        self.assertIn('shiftmatch-example.onrender.com', settings['hosts'])
        self.assertNotIn('testserver', settings['hosts'])
        self.assertNotIn('.onrender.com', settings['hosts'])
        self.assertEqual(settings['proxy'], ['HTTP_X_FORWARDED_PROTO', 'https'])
        self.assertTrue(settings['https'])
        self.assertTrue(settings['session_secure'])
        self.assertTrue(settings['csrf_secure'])

    def test_custom_domains_and_origins_are_trimmed(self):
        settings = self.read_settings(
            DEBUG='False',
            SECRET_KEY='test-secret',
            ALLOWED_HOSTS=' api.example.com, api2.example.com, ',
            CORS_ALLOWED_ORIGINS=' https://frontend.example.com, ',
        )

        self.assertEqual(settings['hosts'], ['api.example.com', 'api2.example.com'])
        self.assertEqual(settings['origins'], ['https://frontend.example.com'])

    def test_production_requires_a_private_secret(self):
        for variables in ({'DEBUG': 'False'}, {'RENDER': 'true'}):
            with self.subTest(variables=variables):
                result = self.settings_process(**variables)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('SECRET_KEY', result.stderr)
