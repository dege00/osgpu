"""Testes do painel de tema: senha, token, validação de arquivos e isolamento do endpoint público."""
import os
import shutil
import tempfile
from io import BytesIO, StringIO
from unittest import mock

from django.contrib.auth.hashers import make_password
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase, override_settings
from PIL import Image
from rest_framework.test import APITestCase

from . import tema as tema_mod
from .models import TemaSistema, Usuario
from .tema_senha import gerar_hash, verificar


SENHA = "SenhaDoPainel#2026"
HASH = gerar_hash(SENHA, iteracoes=1000)  # poucas iterações só para os testes ficarem rápidos
MEDIA = tempfile.mkdtemp(prefix="assistec-tema-")
MP4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 200
WEBM = b"\x1a\x45\xdf\xa3\x9f\x42\x86\x81\x01\x42\x82\x84webm" + b"\x00" * 200


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)


def imagem(formato="PNG", tamanho=(800, 600), modo="RGBA"):
    buf = BytesIO()
    Image.new(modo, tamanho, (10, 120, 200, 255) if modo == "RGBA" else (10, 120, 200)).save(buf, formato)
    return buf.getvalue()


def upload(nome, conteudo, tipo="application/octet-stream"):
    return SimpleUploadedFile(nome, conteudo, content_type=tipo)


@override_settings(PAINEL_TEMA_SENHA_HASH=HASH, MEDIA_ROOT=MEDIA)
class TemaBase(APITestCase):
    def setUp(self):
        cache.clear()

    def token(self):
        r = self.client.post("/api/tema/desbloquear/", {"senha": SENHA}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        return {"HTTP_X_TEMA_TOKEN": r.data["token"]}

    def patch(self, dados, token=None):
        return self.client.patch("/api/tema/", dados, format="multipart", **(token or self.token()))


class SenhaETokenTest(TemaBase):
    def test_hash_nao_tem_cifrao_e_verifica(self):
        self.assertNotIn("$", HASH)
        self.assertTrue(verificar(SENHA, HASH))
        self.assertFalse(verificar("errada", HASH))
        self.assertFalse(verificar(SENHA, ""))
        self.assertFalse(verificar(SENHA, "lixo"))

    def test_senha_errada_403_e_limite_429(self):
        codigos = [self.client.post("/api/tema/desbloquear/", {"senha": "x"}, format="json").status_code for _ in range(6)]
        self.assertEqual(codigos, [403, 403, 403, 403, 403, 429])

    def test_senha_correta_devolve_token(self):
        self.assertIn("token", self.client.post("/api/tema/desbloquear/", {"senha": SENHA}, format="json").data)

    @override_settings(PAINEL_TEMA_SENHA_HASH="")
    def test_sem_variavel_de_ambiente_painel_desativado(self):
        r = self.client.post("/api/tema/desbloquear/", {"senha": SENHA}, format="json")
        self.assertEqual(r.data.get("codigo"), "painel_desativado")
        self.assertEqual(self.client.post("/api/tema/desbloquear/", {"senha": SENHA}, format="json").status_code, 404)
        self.assertEqual(self.client.patch("/api/tema/", {"cor_menu": "#112233"}, format="json").status_code, 404)
        self.assertEqual(self.client.post("/api/tema/restaurar/").status_code, 404)
        self.assertEqual(self.client.get("/api/tema/").status_code, 200)  # leitura continua pública

    def test_sem_token_ou_token_invalido_nao_altera(self):
        self.assertEqual(self.client.patch("/api/tema/", {"cor_menu": "#112233"}, format="json").status_code, 403)
        r = self.client.patch("/api/tema/", {"cor_menu": "#112233"}, format="json", HTTP_X_TEMA_TOKEN="adulterado")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(TemaSistema.carregar().cor_menu, "#13201C")

    def test_token_expirado(self):
        token = self.token()
        with mock.patch.object(tema_mod, "VALIDADE_TOKEN_SEGUNDOS", -1):
            self.assertEqual(self.client.patch("/api/tema/", {"cor_menu": "#112233"}, format="json", **token).status_code, 403)

    def test_login_de_usuario_comum_nao_basta(self):
        Usuario.objects.create_user("u", password="SenhaForte123")
        jwt = self.client.post("/api/auth/login/", {"username": "u", "password": "SenhaForte123"}, format="json").data
        r = self.client.patch("/api/tema/", {"cor_menu": "#112233"}, format="json", HTTP_AUTHORIZATION="Bearer " + jwt["access"])
        self.assertEqual(r.status_code, 403)


class CompatibilidadeESegurancaExtraTest(TemaBase):
    @override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.PBKDF2PasswordHasher"])
    def test_hash_antigo_do_django_continua_funcionando(self):
        """Usa o PBKDF2 real do Django (nos testes o padrão é um hash simples), como o do `.env.local` de quem já configurou."""
        legado = make_password(SENHA)
        self.assertTrue(legado.startswith("pbkdf2_sha256$"))
        self.assertTrue(verificar(SENHA, legado))
        self.assertFalse(verificar("errada", legado))
        with override_settings(PAINEL_TEMA_SENHA_HASH=legado):
            r = self.client.post("/api/tema/desbloquear/", {"senha": SENHA}, format="json")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(self.client.patch("/api/tema/", {"cor_menu": "#112233"}, format="json",
                                               HTTP_X_TEMA_TOKEN=r.data["token"]).status_code, 200)
            self.assertEqual(self.client.post("/api/tema/desbloquear/", {"senha": "errada"}, format="json").status_code, 403)

    def test_token_deixa_de_valer_quando_a_senha_muda(self):
        token = self.token()
        with override_settings(PAINEL_TEMA_SENHA_HASH=gerar_hash("Outra#Senha2026", iteracoes=1000)):
            r = self.client.patch("/api/tema/", {"cor_menu": "#AABBCC"}, format="json", **token)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(TemaSistema.carregar().cor_menu, "#13201C")

    def test_salvar_varias_vezes_nao_e_limitado(self):
        token = self.token()
        codigos = [self.client.patch("/api/tema/", {"cor_menu": f"#1122{i:02d}"}, format="json", **token).status_code for i in range(12)]
        self.assertEqual(set(codigos), {200})

    def test_ogv_gif_e_html_dentro_de_mp4_sao_recusados(self):
        token = self.token()
        gif = BytesIO()
        Image.new("RGB", (30, 30)).save(gif, "GIF")
        casos = [("login_video", upload("v.ogv", b"OggS" + b"\x00" * 100, "video/ogg")),
                 ("login_video", upload("v.mp4", b"<html><script>alert(1)</script></html>", "video/mp4")),
                 ("logo", upload("l.gif", gif.getvalue(), "image/gif"))]
        for campo, arquivo in casos:
            r = self.client.patch("/api/tema/", {campo: arquivo}, format="multipart", **token)
            self.assertEqual(r.status_code, 400, arquivo.name)
        t = TemaSistema.carregar()
        self.assertFalse(t.logo or t.login_video)

    def test_png_com_nome_perigoso_vira_uuid_png(self):
        r = self.patch({"logo": upload("malicioso.html", imagem("PNG", (20, 20), "RGB"), "image/png")})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertRegex(r.data["logo"], r"^/media/tema/[0-9a-f]{32}\.png$")

    def test_erro_de_validacao_nao_apaga_a_midia_antiga(self):
        token = self.token()
        antigo = self.patch({"logo": upload("l.png", imagem())}, token).data["logo"]
        self.assertEqual(self.patch({"login_fundo_tipo": "imagem"}, token).status_code, 400)
        self.assertTrue(os.path.exists(os.path.join(MEDIA, antigo.removeprefix("/media/"))))
        self.assertEqual(TemaSistema.carregar().logo.name, antigo.removeprefix("/media/"))

    def test_sessao_expirada_tem_mensagem_que_o_painel_reconhece(self):
        r = self.client.patch("/api/tema/", {"cor_menu": "#112233"}, format="json", HTTP_X_TEMA_TOKEN="x")
        self.assertEqual(r.status_code, 403)
        self.assertIn("Sessão", r.data["detail"])


class LeituraPublicaTest(TemaBase):
    def test_get_sem_login_e_so_campos_do_tema(self):
        r = self.client.get("/api/tema/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(set(r.data), set(tema_mod.CAMPOS_PUBLICOS))
        self.assertEqual(r.data["cor_menu"], "#13201C")
        self.assertEqual(r["Cache-Control"], "no-cache")

    def test_get_com_token_de_login_vencido_nao_da_401(self):
        r = self.client.get("/api/tema/", HTTP_AUTHORIZATION="Bearer token.vencido.qualquer")
        self.assertEqual(r.status_code, 200)

    def test_urls_de_midia_sao_relativas(self):
        self.patch({"logo": upload("l.png", imagem())})
        self.assertTrue(self.client.get("/api/tema/").data["logo"].startswith("/media/tema/"))


class AlteracaoTest(TemaBase):
    def test_altera_cores_e_posicao(self):
        r = self.patch({"cor_menu": "#112233", "cor_destaque": "#AA5500", "caixa_vertical": "base",
                        "caixa_horizontal": "direita", "caixa_opacidade": "80", "login_cor": "#000000"})
        self.assertEqual(r.status_code, 200, r.data)
        t = TemaSistema.carregar()
        self.assertEqual((t.cor_menu, t.caixa_vertical, t.caixa_horizontal, t.caixa_opacidade), ("#112233", "base", "direita", 80))

    def test_validacoes_de_campos(self):
        token = self.token()
        for dados in ({"cor_menu": "azul"}, {"cor_menu": "#12"}, {"cor_destaque": "#GGGGGG"}, {"caixa_opacidade": "59"},
                      {"caixa_opacidade": "101"}, {"caixa_vertical": "meio-alto"}, {"login_fundo_tipo": "gif"}):
            self.assertEqual(self.patch(dados, token).status_code, 400, dados)

    def test_fundo_imagem_ou_video_exige_arquivo(self):
        token = self.token()
        self.assertEqual(self.patch({"login_fundo_tipo": "imagem"}, token).status_code, 400)
        self.assertEqual(self.patch({"login_fundo_tipo": "video"}, token).status_code, 400)
        self.assertEqual(TemaSistema.carregar().login_fundo_tipo, "cor")

    def test_restaurar_volta_ao_padrao_e_apaga_arquivos(self):
        token = self.token()
        self.patch({"cor_menu": "#112233", "logo": upload("l.png", imagem()),
                    "login_fundo_tipo": "video", "login_video": upload("v.mp4", MP4)}, token)
        caminhos = [TemaSistema.carregar().logo.path, TemaSistema.carregar().login_video.path]
        self.assertTrue(all(os.path.exists(c) for c in caminhos))
        r = self.client.post("/api/tema/restaurar/", **token)
        self.assertEqual(r.status_code, 200)
        t = TemaSistema.carregar()
        self.assertEqual((t.cor_menu, t.login_fundo_tipo, bool(t.logo)), ("#13201C", "cor", False))
        self.assertFalse(any(os.path.exists(c) for c in caminhos))


class ArquivosTest(TemaBase):
    def test_logo_png_reduzido_a_512_e_mantem_transparencia(self):
        self.patch({"logo": upload("grande.png", imagem("PNG", (2000, 1000)))})
        img = Image.open(TemaSistema.carregar().logo.path)
        self.assertEqual(img.format, "PNG")
        self.assertLessEqual(max(img.size), 512)
        self.assertEqual(img.mode, "RGBA")

    def test_logo_recusa_svg_gif_texto_e_mais_de_2mb(self):
        token = self.token()
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
        casos = [upload("a.svg", svg, "image/svg+xml"), upload("a.png", svg, "image/png"),
                 upload("a.gif", imagem("GIF", (50, 50), "RGB"), "image/gif"),
                 upload("a.png", b"isso nao e imagem"),
                 upload("a.png", imagem("PNG", (50, 50)) + b"\x00" * (2 * 1024 * 1024))]
        for arquivo in casos:
            r = self.patch({"logo": arquivo}, token)
            self.assertEqual(r.status_code, 400, arquivo.name)
        self.assertFalse(TemaSistema.carregar().logo)

    def test_imagem_de_fundo_aceita_jpg_e_reduz_a_1920(self):
        r = self.patch({"login_fundo_tipo": "imagem", "login_imagem": upload("f.jpg", imagem("JPEG", (3000, 2000), "RGB"))})
        self.assertEqual(r.status_code, 200, r.data)
        img = Image.open(TemaSistema.carregar().login_imagem.path)
        self.assertLessEqual(max(img.size), 1920)

    def test_imagem_de_fundo_recusa_mais_de_10mb(self):
        grande = imagem("PNG", (50, 50)) + b"\x00" * (10 * 1024 * 1024 + 1)
        self.assertEqual(self.patch({"login_imagem": upload("f.png", grande)}).status_code, 400)

    def test_video_mp4_e_webm_validos(self):
        token = self.token()
        self.assertEqual(self.patch({"login_fundo_tipo": "video", "login_video": upload("a.mp4", MP4)}, token).status_code, 200)
        self.assertTrue(TemaSistema.carregar().login_video.name.endswith(".mp4"))
        self.assertEqual(self.patch({"login_video": upload("b.webm", WEBM)}, token).status_code, 200)
        self.assertTrue(TemaSistema.carregar().login_video.name.endswith(".webm"))

    def test_video_recusa_11mb_texto_renomeado_e_extensao_enganosa(self):
        token = self.token()
        self.assertEqual(self.patch({"login_video": upload("a.mp4", MP4 + b"\x00" * (11 * 1024 * 1024))}, token).status_code, 400)
        self.assertEqual(self.patch({"login_video": upload("a.mp4", b"texto qualquer renomeado para mp4")}, token).status_code, 400)
        self.assertEqual(self.patch({"login_video": upload("a.mp4", imagem("PNG"))}, token).status_code, 400)
        self.assertFalse(TemaSistema.carregar().login_video)

    def test_nome_do_arquivo_enviado_nao_e_usado(self):
        self.patch({"login_video": upload("../../etc/passwd.mp4", MP4)})
        nome = TemaSistema.carregar().login_video.name
        self.assertRegex(nome, r"^tema/[0-9a-f]{32}\.mp4$")

    def test_trocar_arquivo_apaga_o_antigo(self):
        token = self.token()
        self.patch({"logo": upload("a.png", imagem())}, token)
        antigo = TemaSistema.carregar().logo.path
        self.patch({"logo": upload("b.png", imagem(tamanho=(100, 100)))}, token)
        self.assertFalse(os.path.exists(antigo))
        self.assertTrue(os.path.exists(TemaSistema.carregar().logo.path))

    def test_remover_logo(self):
        token = self.token()
        self.patch({"logo": upload("a.png", imagem())}, token)
        caminho = TemaSistema.carregar().logo.path
        self.patch({"remover_logo": "1"}, token)
        self.assertFalse(TemaSistema.carregar().logo)
        self.assertFalse(os.path.exists(caminho))


class ComandoTest(APITestCase):
    def rodar(self, *senhas):
        saida = StringIO()
        with mock.patch("getpass.getpass", side_effect=list(senhas)):
            call_command("gerar_senha_tema", stdout=saida, stderr=StringIO())
        return saida.getvalue()

    def test_gera_linha_para_o_env_que_verifica(self):
        linha = [x for x in self.rodar(SENHA, SENHA).splitlines() if x.startswith("PAINEL_TEMA_SENHA_HASH=")][0]
        self.assertTrue(verificar(SENHA, linha.split("=", 1)[1]))
        self.assertNotIn("$", linha)

    def test_senhas_diferentes_ou_curtas_sao_recusadas(self):
        with self.assertRaises(CommandError):
            self.rodar(SENHA, "outra")
        with self.assertRaises(CommandError):
            self.rodar("curta", "curta")


class MigracaoPreservaTemaTest(TransactionTestCase):
    """Quem já salvou o tema na tabela antiga (migration 0006/0007) não pode perdê-lo ao atualizar."""

    def test_tema_antigo_e_copiado_para_a_tabela_nova(self):
        executor = MigrationExecutor(connection)
        executor.migrate([("core", "0007_tema_upload_seguro")])
        try:
            antigo = executor.loader.project_state([("core", "0007_tema_upload_seguro")]).apps.get_model("core", "Tema")
            antigo.objects.create(pk=1, cor_menu="#616161", cor_destaque="#1F6F54", login_fundo_tipo="imagem",
                                  login_imagem="tema/x.jpg", logo="tema/l.png", caixa_vertical="base", caixa_opacidade=90)
            executor = MigrationExecutor(connection)
            executor.migrate([("core", "0008_tema_sistema")])
            novo = executor.loader.project_state([("core", "0008_tema_sistema")]).apps.get_model("core", "TemaSistema").objects.get(pk=1)
            self.assertEqual((novo.cor_menu, novo.login_fundo_tipo, novo.caixa_vertical, novo.caixa_opacidade),
                             ("#616161", "imagem", "base", 90))
            self.assertEqual((novo.logo.name, novo.login_imagem.name), ("tema/l.png", "tema/x.jpg"))
        finally:
            MigrationExecutor(connection).migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())
