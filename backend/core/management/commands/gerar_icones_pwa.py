"""Gera os ícones do app instalável (PWA) das lojas a partir da logo de cada uma.

Idempotente: pode ser rodado de novo; regera os mesmos arquivos em
/media/pwa/<id>/. Lojas sem logo são ignoradas (continuam com os ícones padrão).
"""
from django.core.management.base import BaseCommand, CommandError

from core.models import Loja
from core.pwa import gerar_icones_pwa


class Command(BaseCommand):
    help = "Gera os ícones do PWA (192, 512, maskable e apple-touch) a partir da logo de cada loja."

    def add_arguments(self, parser):
        parser.add_argument("--loja-id", type=int, default=None, help="Gera só para esta loja.")

    def handle(self, *args, **options):
        if options["loja_id"] is not None:
            if not Loja.objects.filter(pk=options["loja_id"]).exists():
                raise CommandError(f'Loja com id {options["loja_id"]} não encontrada.')
            lojas = Loja.objects.filter(pk=options["loja_id"])
        else:
            lojas = Loja.objects.exclude(logo="").exclude(logo__isnull=True).order_by("id")

        geradas = 0
        sem_logo = 0
        for loja in lojas:
            if not loja.logo:
                sem_logo += 1
                continue
            if gerar_icones_pwa(loja):
                geradas += 1
            else:
                self.stderr.write(self.style.WARNING(
                    f'Loja "{loja.nome}" (id {loja.pk}): logo inválida, ícones não gerados.'))

        if options["loja_id"] is not None and sem_logo:
            self.stdout.write(self.style.WARNING(
                f'Loja id {options["loja_id"]} não tem logo; ícones padrão mantidos.'))
        self.stdout.write(self.style.SUCCESS(f"Ícones gerados para {geradas} loja(s)."))
