from rest_framework.routers import DefaultRouter
from django.urls import path
from .views import (EmpleadoViewSet, HabilidadViewSet, EmpleadoHabilidadViewSet,
    TurnoViewSet, RequisitoViewSet, AsignacionViewSet, GenerarView, ReporteView,
    ReporteHabilidadesView, DemoView)

router = DefaultRouter()
for name, view in [('empleados', EmpleadoViewSet), ('habilidades', HabilidadViewSet),
    ('empleado-habilidades', EmpleadoHabilidadViewSet), ('turnos', TurnoViewSet),
    ('requisitos', RequisitoViewSet), ('asignaciones', AsignacionViewSet)]:
    router.register(name, view)
urlpatterns = [path('generar/', GenerarView.as_view()), path('reporte/', ReporteView.as_view()),
               path('reporte-habilidades/', ReporteHabilidadesView.as_view()),
               path('demo/cargar/', DemoView.as_view())] + router.urls
