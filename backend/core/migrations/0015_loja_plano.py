"""Planos por loja (só adiciona campos).

As lojas que já existiam vão para o plano "completo" e ficam com limite 0 (= sem limite)
de OS por mês e de usuários: nada muda para quem já usa o sistema. As lojas criadas
depois desta migration nascem no plano grátis, com os limites do plano.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0014_temaloja"),
    ]

    operations = [
        migrations.AddField(
            model_name="loja",
            name="plano",
            field=models.CharField(
                choices=[("gratis", "Grátis"), ("basico", "Básico"), ("completo", "Completo")],
                default="completo",
                max_length=12,
            ),
            preserve_default=False,
        ),
        # Daqui em diante, loja nova nasce no grátis (default só no Django; não altera linhas existentes).
        migrations.AlterField(
            model_name="loja",
            name="plano",
            field=models.CharField(
                choices=[("gratis", "Grátis"), ("basico", "Básico"), ("completo", "Completo")],
                default="gratis",
                max_length=12,
            ),
        ),
        migrations.AddField(
            model_name="loja",
            name="limite_os_mes",
            field=models.PositiveIntegerField(blank=True, default=0, null=True, verbose_name="Limite de OS por mês"),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="loja",
            name="limite_usuarios",
            field=models.PositiveIntegerField(blank=True, default=0, null=True, verbose_name="Limite de usuários"),
            preserve_default=False,
        ),
    ]
