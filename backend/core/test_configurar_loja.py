import os
import shutil
import tempfile
from io import BytesIO, StringIO
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from PIL import Image

from .models import Loja, TemaLoja, Usuario

MEDIA_TEMP = tempfile.mkdtemp(prefix="assistec-configurar-loja-")
ARQ_TEMP = tempfile.mkdtemp(prefix="assistec-configurar-arquivos-")


def tearDownModule():
    shutil.rmtree(MEDIA_TEMP, ignore_errors=True)
    shutil.rmtree(ARQ_TEMP, ignore_errors=True)


def escrever(nome, conteudo):
    caminho = os.path.join(ARQ_TEMP, nome)
    with open(caminho, "wb") as fh:
        fh.write(conteudo)
    return caminho


def png_bytes():
    buf = BytesIO()
    Image.new("RGB", (8, 8), "red").save(buf, format="PNG")
    return buf.getvalue()


def mp4_bytes():
    return b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 32


@override_settings(MEDIA_ROOT=MEDIA_TEMP)
class ConfigurarLojaTest(TestCase):
    def setUp(self):
        self.loja = Loja.objects.create(nome="Dukon", slug=None)

    def rodar(self, **opcoes):
        out = StringIO()
        call_command("configurar_loja", "--loja-id", str(self.loja.pk), stdout=out, **opcoes)
        return out.getvalue()

    def test_rejeita_loja_inexistente(self):
        with self.assertRaises(CommandError):
            call_command("configurar_loja", "--loja-id", "999999", stdout=StringIO())

    def test_rejeita_slug_reservado_invalido_e_duplicado(self):
        outro = Loja.objects.create(nome="Outra", slug="ocupado")
        for slug in ("login", "admin", "-x", "x-", "Com Espaço", "joão"):
            with self.assertRaises(CommandError, msg=slug):
                self.rodar(slug=slug)
        with self.assertRaises(CommandError):
            self.rodar(slug="ocupado")
        self.assertIsNone(Loja.objects.get(pk=self.loja.pk).slug)

    def test_rejeita_cor_invalida(self):
        for cor in ("azul", "#12345", "#GGGGGG", "112233"):
            with self.assertRaises(CommandError, msg=cor):
                self.rodar(**{"cor_menu": cor})
        self.assertEqual(TemaLoja.objects.count(), 0)

    def test_rejeita_imagem_grande_invalida_e_video_ruim(self):
        with mock.patch("core.management.commands.configurar_loja.MAX_IMAGEM_BYTES", 10):
            with self.assertRaises(CommandError):
                self.rodar(**{"login_imagem": escrever("ok.png", png_bytes())})
        with self.assertRaises(CommandError):
            self.rodar(**{"login_imagem": escrever("ruim.png", b"conteudo qualquer")})
        with self.assertRaises(CommandError):
            self.rodar(**{"login_video": escrever("ruim.avi", mp4_bytes())})
        with self.assertRaises(CommandError):
            self.rodar(**{"login_video": escrever("falso.mp4", b"nao e video")})
        with mock.patch("core.management.commands.configurar_loja.MAX_VIDEO_BYTES", 10):
            with self.assertRaises(CommandError):
                self.rodar(**{"login_video": escrever("grande.mp4", mp4_bytes())})
        self.assertEqual(TemaLoja.objects.count(), 0)

    def test_configura_com_sucesso_e_nao_cria_usuarios_nem_lojas(self):
        lojas = Loja.objects.count()
        usuarios = Usuario.objects.count()
        saida = self.rodar(
            slug="arthurgpu",
            **{"cor_menu": "#112233", "cor_destaque": "#AABBCC",
               "login_imagem": escrever("login.png", png_bytes()),
               "login_video": escrever("login.mp4", mp4_bytes())},
        )
        self.loja.refresh_from_db()
        self.assertEqual(self.loja.slug, "arthurgpu")
        tema = TemaLoja.objects.get(loja=self.loja)
        self.assertEqual(tema.cor_menu, "#112233")
        self.assertEqual(tema.cor_destaque, "#AABBCC")
        self.assertTrue(tema.login_imagem.name.startswith("tema_loja/imagem/"))
        self.assertTrue(tema.login_video.name.startswith("tema_loja/video/"))
        self.assertIn("configurada", saida)
        self.assertEqual(Loja.objects.count(), lojas)
        self.assertEqual(Usuario.objects.count(), usuarios)
        self.assertEqual(TemaLoja.objects.count(), 1)

    def test_idempotente_nao_troca_arquivos_nem_duplica(self):
        args = {
            "slug": "arthurgpu",
            "login_imagem": escrever("login.png", png_bytes()),
            "login_video": escrever("login.mp4", mp4_bytes()),
        }
        self.rodar(**args)
        tema = TemaLoja.objects.get(loja=self.loja)
        nome_img, nome_vid = tema.login_imagem.name, tema.login_video.name
        self.rodar(**args)
        tema.refresh_from_db()
        self.assertEqual(tema.login_imagem.name, nome_img)
        self.assertEqual(tema.login_video.name, nome_vid)
        self.assertEqual(TemaLoja.objects.count(), 1)
