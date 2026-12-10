"""Sobe o worker local (T-021, `claude/ambiente-desenvolvimento.md`).

`python manage.py worker` = garante os agendamentos (`nucleo.worker.garantir_agendamentos`)
e sobe o `qcluster` do django-q2. Rodar o `qcluster` direto também funciona,
mas não cria nem corrige os agendamentos."""

from django.core.management import call_command
from django.core.management.base import BaseCommand

from nucleo.worker import garantir_agendamentos


class Command(BaseCommand):
    help = "Garante os agendamentos do worker e sobe o qcluster (Ctrl+C para parar)."

    def handle(self, *args, **options):
        criados = garantir_agendamentos()
        for nome in criados:
            self.stdout.write(f"agendado: {nome}")
        self.stdout.write("worker: agendamentos conferidos; subindo o qcluster.")
        call_command("qcluster")
