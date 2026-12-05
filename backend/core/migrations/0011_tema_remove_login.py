from django.db import migrations

CAMPOS_ARQUIVO = ("login_imagem", "login_video")
CAMPOS = ("login_fundo_tipo", "login_cor", "login_imagem", "login_video",
          "caixa_vertical", "caixa_horizontal", "caixa_opacidade")


def apagar_arquivos_do_login(apps, schema_editor):
    """A tela de login tem visual fixo agora: apaga do disco a imagem e o vídeo que o painel de tema tinha salvo."""
    Tema = apps.get_model("core", "Tema")
    for tema in Tema.objects.all():
        for campo in CAMPOS_ARQUIVO:
            arq = getattr(tema, campo)
            if arq:
                try:
                    arq.storage.delete(arq.name)
                except Exception:
                    pass


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0010_usuario_funcoes"),
    ]

    operations = [
        migrations.RunPython(apagar_arquivos_do_login, migrations.RunPython.noop),
        *[migrations.RemoveField(model_name="tema", name=campo) for campo in CAMPOS],
    ]
