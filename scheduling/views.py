from rest_framework.viewsets import ModelViewSet
from rest_framework.views import APIView
from rest_framework.response import Response
from django.db.models import Count, F, Sum
from .mixins import OwnedQuerysetMixin
from .models import Empleado, Habilidad, EmpleadoHabilidad, Turno, RequisitoTurno, Asignacion
from .serializers import (EmpleadoSerializer, HabilidadSerializer, EmpleadoHabilidadSerializer,
    TurnoSerializer, RequisitoTurnoSerializer, AsignacionSerializer, RangoSerializer)




class EmpleadoViewSet(OwnedQuerysetMixin, ModelViewSet):
    queryset = Empleado.objects.prefetch_related('habilidades__habilidad').all()
    serializer_class = EmpleadoSerializer


class HabilidadViewSet(OwnedQuerysetMixin, ModelViewSet):
    queryset = Habilidad.objects.all()
    serializer_class = HabilidadSerializer


class EmpleadoHabilidadViewSet(OwnedQuerysetMixin, ModelViewSet):
    owner_lookup = 'empleado__owner'
    queryset = EmpleadoHabilidad.objects.select_related('habilidad').all()
    serializer_class = EmpleadoHabilidadSerializer


class TurnoViewSet(OwnedQuerysetMixin, ModelViewSet):
    queryset = Turno.objects.prefetch_related('requisitos__habilidad').all()
    serializer_class = TurnoSerializer
    
    


class RequisitoViewSet(OwnedQuerysetMixin, ModelViewSet):
    owner_lookup = 'turno__owner'
    queryset = RequisitoTurno.objects.select_related('habilidad').all()
    serializer_class = RequisitoTurnoSerializer


class AsignacionViewSet(OwnedQuerysetMixin, ModelViewSet):
    owner_lookup = 'turno__owner'
    queryset = Asignacion.objects.select_related('empleado', 'habilidad').all()
    serializer_class = AsignacionSerializer


class GenerarView(APIView):
    def post(self, request):
        from .services.runner import generar
        serializer = RangoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(generar(request.user, **serializer.validated_data))


class ReporteView(APIView):
    def get(self, request):
        from .services.runner import reporte
        serializer = RangoSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        data.pop('reiniciar')
        return Response(reporte(request.user, **data))


class ReporteHabilidadesView(APIView):

    def get(self, request):
        serializer = RangoSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        fecha_desde = serializer.validated_data.get('fecha_desde')
        fecha_hasta = serializer.validated_data.get('fecha_hasta')

        requisitos = RequisitoTurno.objects.filter(
            turno__owner=request.user,
        )

        if fecha_desde:
            requisitos = requisitos.filter(turno__fecha__gte=fecha_desde)

        if fecha_hasta:
            requisitos = requisitos.filter(turno__fecha__lte=fecha_hasta)

        resultado = (
            requisitos
            .values('habilidad', habilidad_nombre=F('habilidad__nombre'))
            .annotate(
                repeticiones=Count('id'),
                cantidad_total=Sum('cantidad'),
            )
            .order_by('habilidad_nombre', 'habilidad')
        )
        return Response(list(resultado))



class DemoView(APIView):
    def post(self, request):
        from .demo import cargar_datos_demo
        if not cargar_datos_demo(request.user):
            return Response({'non_field_errors': ['Ya tienes datos. La demo solo se carga en una cuenta vacía.']}, status=409)
        return Response({'detail': 'Datos de ejemplo cargados: semana del 7 al 13 de diciembre de 2026.'}, status=201)
