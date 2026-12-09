from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from .models import Empleado, Habilidad, EmpleadoHabilidad, Turno, RequisitoTurno, Asignacion


class OwnedSerializer(serializers.ModelSerializer):
    def get_fields(self):
        fields = super().get_fields()
        user = self.context['request'].user
        for name, field in fields.items():
            if isinstance(field, serializers.PrimaryKeyRelatedField) and not field.read_only:
                model = field.queryset.model
                lookup = 'empleado__owner' if model is EmpleadoHabilidad else 'owner'
                field.queryset = field.queryset.filter(**{lookup: user})
                field.error_messages['does_not_exist'] = 'Referencia inválida para este usuario.'
        return fields

    def validate(self, attrs):
        if 'owner' in self.initial_data:
            raise serializers.ValidationError({'owner': ['Este campo no se puede enviar ni modificar.']})
        instance = self.Meta.model()
        if self.instance:
            for field in self.Meta.model._meta.concrete_fields:
                setattr(instance, field.attname, getattr(self.instance, field.attname))
            instance._state.adding = False
        for name, value in attrs.items():
            setattr(instance, name, value)
        if hasattr(instance, 'owner_id'):
            instance.owner = self.context['request'].user
        try:
            instance.full_clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict)
        return attrs


class EmpleadoHabilidadSerializer(OwnedSerializer):
    habilidad_nombre = serializers.CharField(source='habilidad.nombre', read_only=True)

    class Meta:
        model = EmpleadoHabilidad
        fields = ['id', 'empleado', 'habilidad', 'habilidad_nombre', 'nivel']
        validators = []


class EmpleadoSerializer(OwnedSerializer):
    habilidades = EmpleadoHabilidadSerializer(many=True, read_only=True)

    class Meta:
        model = Empleado
        fields = ['id', 'nombre', 'max_horas_semana', 'habilidades']


class HabilidadSerializer(OwnedSerializer):
    class Meta:
        model = Habilidad
        fields = ['id', 'nombre']
        validators = []


class RequisitoTurnoSerializer(OwnedSerializer):
    habilidad_nombre = serializers.CharField(source='habilidad.nombre', read_only=True)

    class Meta:
        model = RequisitoTurno
        fields = ['id', 'turno', 'habilidad', 'habilidad_nombre', 'nivel_min', 'cantidad']
        validators = []


class TurnoSerializer(OwnedSerializer):
    requisitos = RequisitoTurnoSerializer(many=True, read_only=True)

    class Meta:
        model = Turno
        fields = ['id', 'fecha', 'hora_inicio', 'hora_fin', 'sede', 'requisitos']


class AsignacionSerializer(OwnedSerializer):
    empleado_nombre = serializers.CharField(source='empleado.nombre', read_only=True)
    habilidad_nombre = serializers.CharField(source='habilidad.nombre', read_only=True)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        from .services.runner import load
        from .services.matching import State, Requirement
        turno = attrs.get('turno', getattr(self.instance, 'turno', None))
        empleado = attrs.get('empleado', getattr(self.instance, 'empleado', None))
        habilidad = attrs.get('habilidad', getattr(self.instance, 'habilidad', None))
        requirement = RequisitoTurno.objects.filter(turno=turno, habilidad=habilidad).first()
        if requirement is None:
            raise serializers.ValidationError({'habilidad': ['El turno no requiere esta habilidad.']})
        employees, shifts, _, assignments = load(self.context['request'].user)
        if self.instance:
            assignments = [a for a in assignments if not (a.turno_id == self.instance.turno_id
                           and a.empleado_id == self.instance.empleado_id)]
        state = State(employees, shifts, assignments)
        req = Requirement(requirement.pk, turno.pk, habilidad.pk, habilidad.nombre, requirement.nivel_min, requirement.cantidad)
        reason = state.reason(state.employees[empleado.pk], req)
        if reason:
            raise serializers.ValidationError({'empleado': [reason]})
        return attrs

    class Meta:
        model = Asignacion
        fields = ['id', 'turno', 'empleado', 'habilidad', 'empleado_nombre', 'habilidad_nombre']
        validators = []


class RangoSerializer(serializers.Serializer):
    fecha_desde = serializers.DateField(required=False)
    fecha_hasta = serializers.DateField(required=False)
    reiniciar = serializers.BooleanField(default=True)

    def validate(self, attrs):
        if attrs.get('fecha_desde') and attrs.get('fecha_hasta') and attrs['fecha_desde'] > attrs['fecha_hasta']:
            raise serializers.ValidationError({'fecha_hasta': ['Debe ser igual o posterior a fecha_desde.']})
        return attrs


    
    