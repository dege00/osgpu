import os
import shutil
import tempfile
from io import BytesIO, StringIO
from pathlib import Path

from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from PIL import Image, ImageDraw
from rest_framework.test import APITestCase

from . import views
from .models import Cliente, Loja, OrdemServico, Usuario
from .pwa import TAMANHOS, gerar_icones_pwa, icones_existem, url_icone
from .serializers import LojaSerializer

MEDIA_TEMP = tempfile.mkdtemp(prefix="assistec-pwa-")
ARQ_TEMP = tempfile.mkdtemp(prefix="assistec-pwa-arquivos-")


def tearDownModule():
    shutil.rmtree(MEDIA_TEMP, ignore_errors=True)
    shutil.rmtree(ARQ_TEMP, ignore_errors=True)


def limpar_media():
    """Isola cada teste: o PK da loja se repete entre testes e a pasta de mídia é fixa."""
    shutil.rmtree(MEDIA_TEMP, ignore_errors=True)
    os.makedirs(MEDIA_TEMP, exist_ok=True)


def png(tamanho=(48, 48), cor=(30, 120, 200), transparencia=False, nome="logo.png"):
    buf = BytesIO()
    if transparencia:
        img = Image.new("RGBA", tamanho, (0, 0, 0, 0))
        desenho = ImageDraw.Draw(img)
        mx, my = max(1, tamanho[0] // 4), max(1, tamanho[1] // 4)
        desenho.rectangle([mx, my, tamanho[0] - mx - 1, tamanho[1] - my - 1], fill=(*cor, 255))
        img.save(buf, format="PNG")
    else:
        Image.new("RGB", tamanho, cor).save(buf, format="PNG")
    return SimpleUploadedFile(nome, buf.getvalue(), content_type="image/png")


def caminho_icone(loja, arquivo):
    return Path(MEDIA_TEMP) / "pwa" / str(loja.pk) / arquivo


@override_settings(MEDIA_ROOT=MEDIA_TEMP)
class IconesPwaTest(TestCase):
    def setUp(self):
        limpar_media()

    def test_gera_tamanhos_certos_sem_canal_alfa(self):
        loja = Loja.objects.create(nome="Loja Ícones")
        loja.logo.save("logo.png", png(), save=True)
        self.assertTrue(gerar_icones_pwa(loja))
        self.assertTrue(icones_existem(loja))
        for arquivo, lado in TAMANHOS.items():
            with Image.open(caminho_icone(loja, arquivo)) as img:
                self.assertEqual(img.size, (lado, lado), arquivo)
                self.assertNotIn("A", img.getbands(), arquivo)  # fundo sólido, sem transparência

    def test_sem_logo_nao_gera_nada(self):
        loja = Loja.objects.create(nome="Sem Logo")
        self.assertFalse(gerar_icones_pwa(loja))
        self.assertFalse(icones_existem(loja))
        self.assertFalse((Path(MEDIA_TEMP) / "pwa" / str(loja.pk)).exists())

    def test_logo_invalida_nao_gera(self):
        loja = Loja.objects.create(nome="Logo Ruim")
        loja.logo.save("ruim.png", ContentFile(b"isto nao e imagem"), save=True)
        self.assertFalse(gerar_icones_pwa(loja))
        self.assertFalse(icones_existem(loja))

    def test_logo_transparente_larga_e_minuscula(self):
        casos = {
            "transparente": png(transparencia=True),
            "larga": png(tamanho=(400, 100)),
            "minuscula": png(tamanho=(8, 8)),
        }
        for nome, arquivo in casos.items():
            loja = Loja.objects.create(nome=nome)
            loja.logo.save(f"{nome}.png", arquivo, save=True)
            self.assertTrue(gerar_icones_pwa(loja), nome)
            for icon, lado in TAMANHOS.items():
                with Image.open(caminho_icone(loja, icon)) as img:
                    self.assertEqual(img.size, (lado, lado), f"{nome}/{icon}")
                    self.assertNotIn("A", img.getbands(), f"{nome}/{icon}")

    def test_trocar_logo_substitui_arquivos(self):
        loja = Loja.objects.create(nome="Troca")
        loja.logo.save("a.png", png(cor=(220, 20, 20)), save=True)
        self.assertTrue(gerar_icones_pwa(loja))
        antes = caminho_icone(loja, "pwa-512.png").read_bytes()

        loja.logo.save("b.png", png(cor=(20, 20, 220)), save=True)
        self.assertTrue(gerar_icones_pwa(loja))
        depois = caminho_icone(loja, "pwa-512.png").read_bytes()

        self.assertNotEqual(antes, depois)
        arquivos = sorted(p.name for p in (Path(MEDIA_TEMP) / "pwa" / str(loja.pk)).iterdir())
        self.assertEqual(arquivos, sorted(TAMANHOS))  # nada duplicado/renomeado

    def test_serializer_gera_icones_ao_salvar_logo(self):
        loja = Loja.objects.create(nome="Ajustes")
        s = LojaSerializer(loja, data={"logo": png()}, partial=True)
        self.assertTrue(s.is_valid(), s.errors)
        s.save()
        loja.refresh_from_db()
        self.assertTrue(icones_existem(loja))

    def test_comando_configurar_loja_com_logo(self):
        loja = Loja.objects.create(nome="Configurada")
        origem = os.path.join(ARQ_TEMP, "logo.png")
        with open(origem, "wb") as fh:
            fh.write(png().read())
        call_command("configurar_loja", "--loja-id", str(loja.pk), "--logo", origem, stdout=StringIO())
        loja.refresh_from_db()
        self.assertTrue(loja.logo)
        self.assertTrue(icones_existem(loja))


@override_settings(MEDIA_ROOT=MEDIA_TEMP)
class ComandoGerarIconesTest(TestCase):
    def setUp(self):
        limpar_media()

    def test_gera_para_uma_loja_e_e_idempotente(self):
        loja = Loja.objects.create(nome="Uma")
        loja.logo.save("logo.png", png(), save=True)
        call_command("gerar_icones_pwa", "--loja-id", str(loja.pk), stdout=StringIO())
        primeiro = caminho_icone(loja, "pwa-192.png").read_bytes()
        saida = StringIO()
        call_command("gerar_icones_pwa", "--loja-id", str(loja.pk), stdout=saida)
        self.assertIn("1 loja", saida.getvalue())
        self.assertEqual(primeiro, caminho_icone(loja, "pwa-192.png").read_bytes())

    def test_sem_loja_id_pega_so_quem_tem_logo(self):
        com_logo = Loja.objects.create(nome="Com Logo")
        com_logo.logo.save("logo.png", png(), save=True)
        sem_logo = Loja.objects.create(nome="Sem Logo")
        call_command("gerar_icones_pwa", stdout=StringIO())
        self.assertTrue(icones_existem(com_logo))
        self.assertFalse((Path(MEDIA_TEMP) / "pwa" / str(sem_logo.pk)).exists())

    def test_loja_inexistente_falha(self):
        from django.core.management.base import CommandError
        with self.assertRaises(CommandError):
            call_command("gerar_icones_pwa", "--loja-id", "999999", stdout=StringIO())


@override_settings(MEDIA_ROOT=MEDIA_TEMP)
class ManifestLojaTest(APITestCase):
    def setUp(self):
        limpar_media()
        cache.clear()
        self.loja = Loja.objects.create(
            nome="Loja PWA", slug="lojapwa", telefone="86999990000",
            documento="12345678000199", endereco="Rua Secreta, 123",
        )

    def tearDown(self):
        cache.clear()
        super().tearDown()

    def url(self, slug="lojapwa"):
        return f"/api/publico/loja/{slug}/manifest.webmanifest"

    def test_campos_do_manifest(self):
        r = self.client.get(self.url())
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r["Content-Type"].startswith("application/manifest+json"), r["Content-Type"])
        dados = r.json()
        self.assertEqual(dados["name"], "Loja PWA")
        self.assertLessEqual(len(dados["short_name"]), 12)
        self.assertEqual(dados["id"], "/lojapwa")
        self.assertEqual(dados["start_url"], "/lojapwa")
        self.assertEqual(dados["scope"], "/")
        self.assertEqual(dados["display"], "standalone")
        self.assertEqual(dados["lang"], "pt-BR")
        self.assertEqual(dados["theme_color"], "#13201C")
        self.assertEqual(dados["background_color"], "#F3F4EF")
        self.assertEqual([i["src"] for i in dados["icons"]],
                         ["/pwa-192.png", "/pwa-512.png", "/pwa-maskable-512.png"])
        self.assertEqual([i["sizes"] for i in dados["icons"]], ["192x192", "512x512", "512x512"])
        self.assertEqual(dados["icons"][2]["purpose"], "maskable")

    def test_short_name_tem_no_maximo_12_caracteres(self):
        self.loja.nome = "Assistência Técnica Muito Longa"
        self.loja.save()
        r = self.client.get(self.url())
        self.assertEqual(r.status_code, 200)
        self.assertLessEqual(len(r.json()["short_name"]), 12)

    def test_slug_inexistente_devolve_404_generico(self):
        r = self.client.get(self.url("naoexiste"))
        self.assertEqual(r.status_code, 404)
        self.assertNotIn("Loja", r.content.decode())

    def test_usa_icones_gerados_em_media(self):
        self.loja.logo.save("logo.png", png(), save=True)
        self.assertTrue(gerar_icones_pwa(self.loja))
        dados = self.client.get(self.url()).json()
        esperado = [
            url_icone(self.loja, "pwa-192.png"),
            url_icone(self.loja, "pwa-512.png"),
            url_icone(self.loja, "pwa-maskable-512.png"),
        ]
        self.assertEqual([i["src"] for i in dados["icons"]], esperado)
        for src in esperado:
            self.assertTrue(src.startswith(f"/media/pwa/{self.loja.pk}/"), src)

    def test_manifest_so_tem_dados_publicos(self):
        r = self.client.get(self.url())
        dados = r.json()
        self.assertEqual(set(dados), {
            "name", "short_name", "id", "start_url", "scope", "display",
            "theme_color", "background_color", "lang", "icons",
        })
        corpo = r.content.decode()
        for proibido in ("86999990000", "12345678000199", "Rua Secreta"):
            self.assertNotIn(proibido, corpo)

    # None = requisição sem o cabeçalho Accept.
    ACEITES = ("application/manifest+json", "*/*", "text/html", "application/manifest+json,*/*;q=0.8",
               "image/png", "invalido", "", None)

    def pedir(self, accept, slug="lojapwa"):
        return self.client.get(self.url(slug), **({} if accept is None else {"HTTP_ACCEPT": accept}))

    def test_responde_200_com_qualquer_accept(self):
        for com_icones in (False, True):
            if com_icones:
                self.loja.logo.save("logo.png", png(), save=True)
                self.assertTrue(gerar_icones_pwa(self.loja))
            cache.clear()
            esperado = self.pedir("*/*").content  # já funcionava antes: é a referência do conteúdo e dos ícones
            self.assertEqual(b"/media/pwa/" in esperado, com_icones)
            for accept in self.ACEITES:
                with self.subTest(accept=accept, com_icones=com_icones):
                    r = self.pedir(accept)
                    self.assertEqual(r.status_code, 200)
                    self.assertEqual(r["Content-Type"], "application/manifest+json")
                    self.assertEqual(r.content, esperado)

    def test_loja_inexistente_404_com_qualquer_accept(self):
        for accept in self.ACEITES:
            with self.subTest(accept=accept):
                r = self.pedir(accept, slug="naoexiste")
                self.assertEqual(r.status_code, 404)
                self.assertEqual(r["Content-Type"], "application/json")

    def test_throttle_igual_ao_endpoint_publico(self):
        self.assertEqual(views.loja_manifest.cls.throttle_scope, "publico")


@override_settings(MEDIA_ROOT=MEDIA_TEMP)
class NaoRegressaoWhiteLabelPwaTest(TestCase):
    def setUp(self):
        limpar_media()

    def test_contagens_nao_mudam_com_manifest_e_icones(self):
        loja = Loja.objects.create(nome="Fictícia", slug="ficticia")
        loja.logo.save("logo.png", png(), save=True)
        Usuario.objects.create_user("ana", password="SenhaForte123", loja=loja, cargo="admin")
        cliente = Cliente.objects.create(loja=loja, nome="Cliente Fictício", telefone="86999990000")
        OrdemServico.objects.create(loja=loja, cliente=cliente, tipo_aparelho="Celular",
                                    imei="12345678901234", defeito="Tela")

        def contagens():
            return (Loja.objects.count(), Usuario.objects.count(),
                    Cliente.objects.count(), OrdemServico.objects.count())

        antes = contagens()
        self.client.get("/api/publico/loja/ficticia/manifest.webmanifest")
        gerar_icones_pwa(loja)
        s = LojaSerializer(loja, data={"logo": png(cor=(0, 120, 0))}, partial=True)
        self.assertTrue(s.is_valid(), s.errors)
        s.save()

        self.assertEqual(antes, contagens())
