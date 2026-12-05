from django.db import migrations, models

# Lista fixa aqui (e não importada de core/funcoes.py): a migration precisa dar sempre o
# mesmo resultado, mesmo que o catálogo mude no futuro.
TODAS = [
    "os.ver_todas", "os.criar", "os.editar", "os.excluir", "os.receber",
    "clientes.editar",
    "estoque.editar", "servicos.editar", "custos.ver",
    "financeiro.ver", "financeiro.lancar",
    "loja.configurar", "dados.exportar",
]


def preservar_acessos(apps, schema_editor):
    """Antes das funções, atendente e técnico podiam tudo (menos gerenciar usuários), e o
    técnico só via as OS dele e as sem técnico. Mantém exatamente isso para ninguém perder
    acesso no deploy; depois o administrador desmarca o que quiser."""
    Usuario = apps.get_model("core", "Usuario")
    for u in Usuario.objects.exclude(cargo="admin"):
        u.funcoes = [f for f in TODAS if not (u.cargo == "tecnico" and f == "os.ver_todas")]
        u.save(update_fields=["funcoes"])


class Migration(migrations.Migration):
    dependencies = [("core", "0009_servico_itemos_servico")]

    operations = [
        migrations.AddField(model_name="usuario", name="funcoes",
                            field=models.JSONField(blank=True, default=list)),
        migrations.RunPython(preservar_acessos, migrations.RunPython.noop),
    ]
