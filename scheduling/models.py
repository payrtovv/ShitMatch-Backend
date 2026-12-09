from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models


class ValidatedModel(models.Model):
    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class OwnedModel(ValidatedModel):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+')

    class Meta:
        abstract = True
        ordering = ['id']


class Empleado(OwnedModel):
    nombre = models.CharField(max_length=120)
    max_horas_semana = models.PositiveIntegerField(validators=[MinValueValidator(1)])

    def __str__(self):
        return self.nombre


class Habilidad(OwnedModel):
    nombre = models.CharField(max_length=100)

    class Meta(OwnedModel.Meta):
        constraints = [models.UniqueConstraint(fields=['owner', 'nombre'], name='habilidad_owner_nombre')]

    def __str__(self):
        return self.nombre


LEVEL = [MinValueValidator(1), MaxValueValidator(5)]


class EmpleadoHabilidad(ValidatedModel):
    empleado = models.ForeignKey(Empleado, on_delete=models.CASCADE, related_name='habilidades')
    habilidad = models.ForeignKey(Habilidad, on_delete=models.CASCADE)
    nivel = models.PositiveSmallIntegerField(validators=LEVEL)

    class Meta:
        ordering = ['id']
        constraints = [models.UniqueConstraint(fields=['empleado', 'habilidad'], name='empleado_habilidad_unica')]

    def clean(self):
        if self.empleado_id and self.habilidad_id and self.empleado.owner_id != self.habilidad.owner_id:
            raise ValidationError({'habilidad': 'Debe pertenecer al mismo usuario que el empleado.'})

    def __str__(self):
        return f'{self.empleado}: {self.habilidad} ({self.nivel})'


class Turno(OwnedModel):
    fecha = models.DateField()
    hora_inicio = models.TimeField()
    hora_fin = models.TimeField()
    sede = models.CharField(max_length=120)

    def clean(self):
        if self.hora_inicio and self.hora_fin:
            if self.hora_fin <= self.hora_inicio:
                raise ValidationError({'hora_fin': 'Debe ser posterior al inicio; no se cruza medianoche.'})
            if any(t.second or t.microsecond for t in [self.hora_inicio, self.hora_fin]):
                raise ValidationError({'hora_inicio': 'Use horas con precisión de minutos (HH:MM).'})

    def __str__(self):
        return f'{self.fecha} {self.hora_inicio:%H:%M}–{self.hora_fin:%H:%M} · {self.sede}'


class RequisitoTurno(ValidatedModel):
    turno = models.ForeignKey(Turno, on_delete=models.CASCADE, related_name='requisitos')
    habilidad = models.ForeignKey(Habilidad, on_delete=models.CASCADE)
    nivel_min = models.PositiveSmallIntegerField(validators=LEVEL)
    cantidad = models.PositiveIntegerField(validators=[MinValueValidator(1)])

    class Meta:
        ordering = ['id']
        constraints = [models.UniqueConstraint(fields=['turno', 'habilidad'], name='turno_habilidad_unica')]

    def clean(self):
        if self.turno_id and self.habilidad_id and self.turno.owner_id != self.habilidad.owner_id:
            raise ValidationError({'habilidad': 'Debe pertenecer al mismo usuario que el turno.'})

    def __str__(self):
        return f'{self.turno}: {self.cantidad} × {self.habilidad}'


class Asignacion(ValidatedModel):
    turno = models.ForeignKey(Turno, on_delete=models.CASCADE, related_name='asignaciones')
    empleado = models.ForeignKey(Empleado, on_delete=models.CASCADE, related_name='asignaciones')
    habilidad = models.ForeignKey(Habilidad, on_delete=models.CASCADE)

    class Meta:
        ordering = ['id']
        constraints = [models.UniqueConstraint(fields=['turno', 'empleado'], name='turno_empleado_unico')]

    def clean(self):
        if self.turno_id:
            errors = {}
            for field in ['empleado', 'habilidad']:
                if getattr(self, field + '_id') and getattr(self, field).owner_id != self.turno.owner_id:
                    errors[field] = 'Debe pertenecer al mismo usuario que el turno.'
            if errors:
                raise ValidationError(errors)

    def __str__(self):
        return f'{self.empleado} → {self.turno} ({self.habilidad})'
