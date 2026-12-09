# ShiftMatch — Backend

## Desarrollo local

```powershell
py -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py seed_demo
.\venv\Scripts\python.exe manage.py runserver
```

Cuenta demo: `demo` / `demo12345`. Las variables se leen del entorno; Django no carga archivos `.env` automáticamente. Sin variables, funciona en modo local con SQLite en `db.sqlite3`.

## Desplegar en Render

Esta carpeta ya es un repositorio Git independiente: sube su contenido a un repositorio de GitHub, con `manage.py` y `render.yaml` en la raíz.

1. En Render elige **New → Blueprint** y conecta ese repositorio.
2. El archivo `render.yaml` propone un servicio Starter y un disco persistente de 1 GB. Ambos son de pago. Revisa el coste antes de confirmar en Render.
3. Cuando Render lo solicite, configura:
   - `SECRET_KEY`: una clave privada generada con `python -c "import secrets; print(secrets.token_urlsafe(64))"`.
   - `CORS_ALLOWED_ORIGINS`: la URL HTTPS exacta de tu frontend, sin barra final. Por ejemplo, `https://shiftmatch-ejemplo.netlify.app`. Puedes obtener esa URL creando primero el sitio en Netlify.
4. Despliega. El build instala dependencias y recoge archivos estáticos; el arranque aplica migraciones y ejecuta Gunicorn con un worker.
5. Copia la URL del backend a `VITE_API_URL` en Netlify, añadiendo `/api`, y despliega otra vez el frontend.

El dominio de Render se admite mediante `RENDER_EXTERNAL_HOSTNAME`. Para usar otro dominio añade `ALLOWED_HOSTS`, con nombres separados por comas y sin protocolo ni ruta. `.python-version` selecciona Python 3.14; elimina cualquier `PYTHON_VERSION` antiguo que sobrescriba esta selección.

SQLite se guarda en `/var/data/db.sqlite3`. No elimines el disco si necesitas conservar los datos. Las migraciones deben ejecutarse al arrancar: el disco no está disponible durante el build ni el predeploy. No se suben automáticamente la base local ni sus usuarios.

Para cargar la cuenta demo en producción ejecuta una vez, desde la Shell de Render:

```bash
python manage.py seed_demo
```

También puedes registrar una cuenta nueva y usar el botón de datos de ejemplo. La demo tiene turnos del 7 al 13 de diciembre de 2026.

## Variables

Consulta `.env.production.example`. `DEBUG=False` exige una `SECRET_KEY`; en producción se habilitan HTTPS, cookies seguras y HSTS. El reconocimiento del proxy HTTPS solo se activa en Render. Nunca subas valores secretos a Git ni copies el `.env.example` de desarrollo a producción.

Si creas el servicio manualmente, copia `buildCommand`, `startCommand`, variables y disco desde `render.yaml`; ese archivo solo configura automáticamente un despliegue creado como Blueprint.

## Pruebas

```powershell
.\venv\Scripts\python.exe manage.py test
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py makemigrations --check --dry-run
```

Referencias: [Render: discos](https://render.com/docs/disks), [variables del entorno](https://render.com/docs/environment-variables), [versión de Python](https://render.com/docs/python-version), [WhiteNoise](https://whitenoise.readthedocs.io/en/stable/django.html).
