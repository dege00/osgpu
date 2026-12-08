import shutil
import tempfile
from io import BytesIO

from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase

from .apelidos import erro_apelido
from .models import Loja, TemaLoja, Usuario

MEDIA_TEMP = tempfile.mkdtemp(prefix="assistec-loja-publica-")


def tearDownModule():
    shutil.rmtree(MEDIA_TEMP, ignore_errors=True)


def png(nome="logo.png"):
    buf = BytesIO()
    Image.new("RGB", (16, 16), "blue").save(buf, format="PNG")
    return SimpleUploadedFile(nome, buf.getvalue(), content_type="image/png")


@override_settings(MEDIA_ROOT=MEDIA_TEMP)
class LojaPublicaTest(APITestCase):
    def setUp(self):
        cache.clear()
        self.loja = Loja.objects.create(
            nome="Arthur GPU", slug="arthurgpu", telefone="86999990000",
            documento="12345678000199", endereco="Rua Secreta, 123",
        )
        self.tema = TemaLoja.objects.create(loja=self.loja, cor_menu="#101010", cor_destaque="#20A060")

    def tearDown(self):
        cache.clear()
        super().tearDown()

    def test_retorna_apenas_os_campos_publicos(self):
        r = self.client.get("/api/publico/loja/arthurgpu/")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(set(r.data), {
            "nome", "slug", "logo", "cor_menu", "cor_destaque", "login_imagem", "login_video",
        })
        self.assertEqual(r.data["nome"], "Arthur GPU")
        self.assertEqual(r.data["slug"], "arthurgpu")
        self.assertEqual(r.data["cor_menu"], "#101010")
        self.assertEqual(r.data["cor_destaque"], "#20A060")
        for proibido in ("telefone", "documento", "endereco", "id"):
            self.assertNotIn(proibido, r.data)
        corpo = str(r.data)
        self.assertNotIn("86999990000", corpo)
        self.assertNotIn("12345678000199", corpo)
        self.assertNotIn("Rua Secreta", corpo)

    def test_slug_inexistente_devolve_404_generico(self):
        r = self.client.get("/api/publico/loja/naoexiste/")
        self.assertEqual(r.status_code, 404)
        self.assertNotIn("Loja", str(r.data))

    def test_usa_cores_do_tema_global_quando_a_loja_nao_tem(self):
        self.tema.delete()
        r = self.client.get("/api/publico/loja/arthurgpu/")
        self.assertEqual(r.status_code, 200)
        from .models import Tema
        global_tema = Tema.carregar()
        self.assertEqual(r.data["cor_menu"], global_tema.cor_menu)
        self.assertEqual(r.data["cor_destaque"], global_tema.cor_destaque)
        self.assertIsNone(r.data["login_imagem"])
        self.assertIsNone(r.data["login_video"])

    def test_midias_saem_com_caminho_relativo_media(self):
        self.loja.logo.save("logo.png", png(), save=True)
        self.tema.login_imagem.save("login.png", png("login.png"), save=True)
        self.tema.login_video.save("login.mp4", SimpleUploadedFile("login.mp4", b"0123456789", content_type="video/mp4"),
                                   save=True)
        r = self.client.get("/api/publico/loja/arthurgpu/")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertTrue(r.data["logo"].startswith("/media/logos/"))
        self.assertTrue(r.data["login_imagem"].startswith("/media/tema_loja/imagem/"))
        self.assertTrue(r.data["login_video"].startswith("/media/tema_loja/video/"))
        for campo in ("logo", "login_imagem", "login_video"):
            self.assertNotIn("http", r.data[campo])

    def test_throttle_de_leitura_anonima(self):
        for i in range(60):
            r = self.client.get("/api/publico/loja/arthurgpu/")
            self.assertEqual(r.status_code, 200, i)
        r = self.client.get("/api/publico/loja/arthurgpu/")
        self.assertEqual(r.status_code, 429)

    def test_apelido_reservado_e_duplicado_recusados(self):
        for ruim in ("login", "os", "api", "admin", "r", "manifest.webmanifest"):
            self.assertIsNotNone(erro_apelido(ruim), ruim)
        for ruim in ("ARTURGPU", "-arthur", "arthur-", "arthur_gpu", "joão", "a" * 41):
            self.assertIsNotNone(erro_apelido(ruim), ruim)
        self.assertIsNone(erro_apelido("arthur-gpu2"))
        self.assertIsNotNone(erro_apelido("arthurgpu"))
        self.assertIsNone(erro_apelido("arthurgpu", ignorar_pk=self.loja.pk))
        with self.assertRaises(DjangoValidationError):
            Loja(nome="Duplicada", slug="arthurgpu").full_clean()
        with self.assertRaises(DjangoValidationError):
            Loja(nome="Reservada", slug="login").full_clean()

class EuIdentidadeTest(APITestCase):
    def setUp(self):
        self.loja = Loja.objects.create(nome="Dukon", slug="dukon")
        self.usuario = Usuario.objects.create_user("ana", password="SenhaForte123", loja=self.loja, cargo="admin")
        self.client.force_authenticate(user=self.usuario)

    def test_eu_traz_slug_e_tema_nulo(self):
        r = self.client.get("/api/auth/eu/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["loja"]["slug"], "dukon")
        self.assertIsNone(r.data["loja"]["tema"])

    def test_eu_traz_cores_do_tema_da_loja(self):
        TemaLoja.objects.create(loja=self.loja, cor_menu="#010203", cor_destaque="#040506")
        r = self.client.get("/api/auth/eu/")
        self.assertEqual(r.data["loja"]["tema"], {"cor_menu": "#010203", "cor_destaque": "#040506"})

    def test_slug_nao_pode_ser_alterado_pelo_endpoint(self):
        self.client.patch("/api/auth/eu/", {"loja": {"slug": "hack"}}, format="json")
        self.loja.refresh_from_db()
        self.assertEqual(self.loja.slug, "dukon")
