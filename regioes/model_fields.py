from django import forms
from django.db import models

from .services import normalizar_cep


class CampoFormularioCep(forms.CharField):
    """Normaliza ANTES da validação de tamanho do form — senão o CEP com
    hífen que qualquer pessoa digita (`09010-000`, 9 caracteres) estoura o
    `max_length=8` no próprio formulário, antes do código de negócio rodar."""

    def to_python(self, value):
        value = super().to_python(value)
        return normalizar_cep(value) if value else value


class CampoCep(models.CharField):
    """CEP armazenado só em dígitos (§3.8.1). Usa `CampoFormularioCep` para
    que Admin e qualquer `ModelForm` normalizem no mesmo lugar — a regra não
    pode depender de cada formulário lembrar de chamar `normalizar_cep`."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("max_length", 8)
        super().__init__(*args, **kwargs)

    def formfield(self, **kwargs):
        kwargs["form_class"] = CampoFormularioCep
        return super().formfield(**kwargs)
