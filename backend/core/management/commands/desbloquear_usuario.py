from django.core.management.base import BaseCommand, CommandError

from core.models import Usuario
from core.tentativas import zerar


class Command(BaseCommand):
    help = "Libera um usuário bloqueado por senha errada (reativa a conta e zera as tentativas)."

    def add_arguments(self, parser):
        parser.add_argument("--usuario", required=True, help="Login do usuário.")

    def handle(self, *args, **options):
        try:
            usuario = Usuario.objects.get(username__iexact=options["usuario"])
        except Usuario.DoesNotExist:
            raise CommandError(f'O usuário "{options["usuario"]}" não existe.') from None
        if not usuario.is_active:
            usuario.is_active = True
            usuario.save(update_fields=["is_active"])
        zerar(usuario)
        self.stdout.write(self.style.SUCCESS(f'Usuário "{usuario.username}" liberado.'))
