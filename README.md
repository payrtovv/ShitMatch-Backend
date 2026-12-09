# ShiftMatch — Backend en Render con PostgreSQL

El frontend está publicado en **https://shiftmatchh.netlify.app**. El backend usa Django REST Framework con **TokenAuthentication**, no sesiones entre dominios ni JWT. No se habilitan cookies compartidas ni `CORS_ALLOW_CREDENTIALS`.

## Desarrollo local

Desde la carpeta que contiene `manage.py`:

```powershell
py -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe manage.py migrate
.\venv\Scripts\python.exe manage.py runserver
```

Sin `DATABASE_URL`, se usa SQLite en `backend/db.sqlite3`. `DEBUG` es `False` por defecto; el servidor local sigue accesible por HTTP. Para depurar, exporta `$env:DEBUG = 'True'`. La clave de respaldo es pública y solo sirve para desarrollo local: en Render o con PostgreSQL se exige `SECRET_KEY`.

Los archivos `.env.example` y `.env.production.example` documentan las variables; Django no los carga automáticamente. Exporta los valores en el entorno o configúralos desde Render.

## Despliegue en Render

1. Crea una base PostgreSQL en Render y copia su **Internal Database URL**. La base y el servicio deben estar en la misma región.
2. En el panel selecciona **New → Web Service**, conecta este repositorio y elige Python. Si `manage.py` está en la raíz del repositorio, deja vacío Root Directory; si subes el proyecto completo en un solo repositorio, usa `backend`.
3. Usa **Build Command: `./build.sh`**.
4. Usa **Start Command:**

```bash
gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 1 --access-logfile - --error-logfile -
```

5. Define las siguientes variables, sustituyendo el dominio de ejemplo por el que asigne Render:

| Variable | Valor |
| --- | --- |
| `SECRET_KEY` | Clave privada generada con `python -c "import secrets; print(secrets.token_urlsafe(64))"` |
| `DEBUG` | `False` |
| `ALLOWED_HOSTS` (opcional) | Dominios adicionales, por ejemplo `api.ejemplo.com`, sin protocolo ni ruta |
| `DATABASE_URL` | Internal Database URL de PostgreSQL, copiada desde Render |
| `CORS_ALLOWED_ORIGINS` | `https://shiftmatchh.netlify.app` |
| `CSRF_TRUSTED_ORIGINS` | `https://shiftmatchh.netlify.app` |

Las URLs de los orígenes llevan HTTPS y no terminan en `/`. Render define `RENDER_EXTERNAL_HOSTNAME` automáticamente: Django añade ese host a `ALLOWED_HOSTS` y su origen `https://...` a `CSRF_TRUSTED_ORIGINS`, conservando los valores configurados y evitando duplicados. No necesitas crear esa variable ni copiar manualmente el dominio de Render. `.python-version` selecciona Python 3.14; no lo sobrescribas con una versión incompatible.

`build.sh` instala dependencias, recoge estáticos y aplica migraciones. Tiene finales de línea LF y debe conservar el permiso ejecutable en Git. PostgreSQL está disponible durante el build; ya no se necesita un disco persistente para SQLite ni `SQLITE_PATH`.

No se transfieren automáticamente los usuarios ni los datos de la SQLite local. No elimines un disco antiguo de Render si contiene datos que necesitas conservar. El script aplica las migraciones a la nueva base, sin copiar sus registros.

## Conectar Netlify

En el proyecto existente de Netlify define, con alcance de build:

```text
VITE_API_URL=https://tu-backend.onrender.com/api
```

Vuelve a desplegar el frontend para incorporar esa dirección. No hay que cambiar los archivos React para conectar la API.

## Verificar

```powershell
.\venv\Scripts\python.exe manage.py check
.\venv\Scripts\python.exe manage.py check --deploy
.\venv\Scripts\python.exe manage.py collectstatic --no-input
.\venv\Scripts\python.exe manage.py test
```

En el entorno local sin variables, `check --deploy` puede advertir sobre la clave de desarrollo, la redirección HTTPS y HSTS: son valores locales, no la configuración de Render. En Render se requiere una clave privada y se habilitan HTTPS, cookies seguras y HSTS con `DEBUG=False`.

Gunicorn solo se instala en sistemas que no sean Windows. En Windows se utiliza `runserver`; Render ejecuta Linux y utiliza Gunicorn.

La ruta `/api/auth/me/` debe devolver JSON con estado 401 al abrirla sin token. Para probar la app, registra una cuenta desde Netlify y carga datos de ejemplo. El comando opcional `python manage.py seed_demo` crea `demo` / `demo12345` si necesitas esa cuenta de demostración.

Referencias: [Django en Render](https://render.com/docs/deploy-django), [dj-database-url](https://pypi.org/project/dj-database-url/).
