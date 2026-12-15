"""Loja nova nasce com termo de garantia vazio.

Só muda o valor padrão usado pelo Django ao criar lojas daqui em diante. Não altera
nenhuma linha: as lojas existentes mantêm o termo que já têm gravado.
"""
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0015_loja_plano"),
    ]

    operations = [
        migrations.AlterField(
            model_name="loja",
            name="termo_garantia",
            field=models.TextField(blank=True, default=""),
        ),
    ]
