"""Marca se o lojista do plano básico já usou a única troca de nome da loja (só adiciona o campo)."""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0016_loja_termo_garantia_vazio"),
    ]

    operations = [
        migrations.AddField(
            model_name="loja",
            name="nome_alterado",
            field=models.BooleanField(default=False, verbose_name="Nome já alterado pelo lojista (plano básico)"),
        ),
    ]
