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
            'CSRF_TRUSTED_ORIGINS', 'DATABASE_URL', 'RENDER', 'RENDER_EXTERNAL_HOSTNAME',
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
    'csrf_origins': settings.CSRF_TRUSTED_ORIGINS,
    'database': str(settings.DATABASES['default']['NAME']),
    'database_engine': settings.DATABASES['default']['ENGINE'],
    'connection_age': settings.DATABASES['default']['CONN_MAX_AGE'],
    'proxy': getattr(settings, 'SECURE_PROXY_SSL_HEADER', None),
    'https': settings.SECURE_SSL_REDIRECT,
    'session_secure': settings.SESSION_COOKIE_SECURE,
    'csrf_secure': settings.CSRF_COOKIE_SECURE,
    'authentication': settings.REST_FRAMEWORK['DEFAULT_AUTHENTICATION_CLASSES'],
    'credentials': getattr(settings, 'CORS_ALLOW_CREDENTIALS', False),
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

        self.assertFalse(settings['debug'])
        self.assertIn('localhost', settings['hosts'])
        self.assertTrue(settings['database'].endswith('db.sqlite3'))
        self.assertEqual(settings['database_engine'], 'django.db.backends.sqlite3')
        self.assertEqual(settings['connection_age'], 600)
        self.assertFalse(settings['https'])
        self.assertEqual(settings['proxy'], ['HTTP_X_FORWARDED_PROTO', 'https'])

    def test_render_uses_https_and_exact_assigned_hostname(self):
        settings = self.read_settings(
            RENDER='true',
            RENDER_EXTERNAL_HOSTNAME='shiftmatch-example.onrender.com',
            SECRET_KEY='test-secret',
            DATABASE_URL='postgresql://example:example@db.invalid:5432/shiftmatch',
        )

        self.assertFalse(settings['debug'])
        self.assertEqual(settings['database'], 'shiftmatch')
        self.assertEqual(settings['database_engine'], 'django.db.backends.postgresql')
        self.assertEqual(settings['connection_age'], 600)
        self.assertIn('shiftmatch-example.onrender.com', settings['hosts'])
        self.assertIn('https://shiftmatch-example.onrender.com', settings['csrf_origins'])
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
            CORS_ALLOWED_ORIGINS=' https://shiftmatchh.netlify.app/, https://api.example.com/ , ',
            CSRF_TRUSTED_ORIGINS=' https://shiftmatchh.netlify.app/, https://api.example.com/, ',
        )

        self.assertEqual(settings['hosts'], ['api.example.com', 'api2.example.com'])
        expected_origins = ['https://shiftmatchh.netlify.app', 'https://api.example.com']
        self.assertEqual(settings['origins'], expected_origins)
        self.assertEqual(settings['csrf_origins'], expected_origins)

    def test_render_preserves_custom_hosts_and_csrf_origins_without_duplicates(self):
        render_origin = 'https://shiftmatch-example.onrender.com'
        frontend_origin = 'https://shiftmatchh.netlify.app'

        for origins in (
            frontend_origin,
            f'{frontend_origin},{render_origin}',
        ):
            with self.subTest(origins=origins):
                settings = self.read_settings(
                    RENDER='true',
                    RENDER_EXTERNAL_HOSTNAME='shiftmatch-example.onrender.com',
                    SECRET_KEY='test-secret',
                    DATABASE_URL='postgresql://example:example@db.invalid:5432/shiftmatch',
                    ALLOWED_HOSTS='api.example.com,shiftmatch-example.onrender.com',
                    CSRF_TRUSTED_ORIGINS=origins,
                )

                self.assertIn('api.example.com', settings['hosts'])
                self.assertEqual(settings['hosts'].count('shiftmatch-example.onrender.com'), 1)
                self.assertEqual(settings['csrf_origins'], [frontend_origin, render_origin])

    def test_debug_can_be_enabled_explicitly_for_local_development(self):
        settings = self.read_settings(DEBUG='True')

        self.assertTrue(settings['debug'])
        self.assertFalse(settings['session_secure'])
        self.assertFalse(settings['csrf_secure'])
        self.assertIsNone(settings['proxy'])

    def test_token_auth_does_not_enable_cross_domain_cookie_auth(self):
        settings = self.read_settings()

        self.assertEqual(settings['authentication'], [
            'rest_framework.authentication.TokenAuthentication',
        ])
        self.assertFalse(settings['credentials'])

    def test_production_requires_a_private_secret(self):
        for variables in (
            {'RENDER': 'true'},
            {'DATABASE_URL': 'postgresql://example:example@db.invalid:5432/shiftmatch'},
        ):
            with self.subTest(variables=variables):
                result = self.settings_process(**variables)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('SECRET_KEY', result.stderr)

    def test_render_cannot_silently_fall_back_to_ephemeral_sqlite(self):
        result = self.settings_process(RENDER='true', SECRET_KEY='test-secret')

        self.assertNotEqual(result.returncode, 0)
        self.assertIn('DATABASE_URL', result.stderr)
