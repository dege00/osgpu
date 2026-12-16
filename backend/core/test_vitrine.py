"""Vitrine, etapa 1: planos, limites, fotos, WhatsApp, API do lojista e migration."""
import shutil
import tempfile
import threading
import unittest
from io import BytesIO
from pathlib import Path
from unittest import mock

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from PIL import Image
from rest_framework.test import APIClient

from . import planos
from .funcoes import MODELOS
from .models import Loja, ProdutoVitrine, Servico, Usuario, Vitrine
from .test_planos_travas import SENHA, BasePlano
from .tests import COMO_ANTES_DOS_PLANOS
from .vitrine import itens_visiveis_vitrine, normalizar_whatsapp

MEDIA_TEMP = tempfile.mkdtemp(prefix="assistec-vitrine-")
PRODUTOS = "/api/vitrine/produtos/"
SERVICOS = "/api/vitrine/servicos/"
CAPA = "/api/vitrine/capa/"


def tearDownModule():
    shutil.rmtree(MEDIA_TEMP, ignore_errors=True)


def imagem(tamanho=(40, 30), formato="JPEG", nome="foto.jpg", modo="RGB", cor=None, **salvar):
    buf = BytesIO()
    Image.new(modo, tamanho, cor or 0).save(buf, formato, **salvar)
    return SimpleUploadedFile(nome, buf.getvalue())


@override_settings(MEDIA_ROOT=MEDIA_TEMP)
class BaseVitrine(BasePlano):
    def produtos(self, loja, n, com_foto=0, **campos):
        """Cria direto no banco; os `com_foto` primeiros (na ordem da vitrine) têm foto, sem arquivo em disco."""
        return ProdutoVitrine.objects.bulk_create([
            ProdutoVitrine(loja=loja, nome=f"Produto {i:03d}", foto=f"vitrine/{loja.pk}/{i}.webp" if i < com_foto else "",
                           **campos) for i in range(n)])

    def criar(self, **campos):
        return self.client.post(PRODUTOS, {"nome": "Capinha", **campos}, format="json")

    def enviar_foto(self, produto, arquivo=None):
        return self.client.post(f"{PRODUTOS}{produto.pk}/foto/", {"foto": arquivo or imagem()}, format="multipart")

    def enviar_capa(self, arquivo=None):
        return self.client.post(CAPA, {"capa": arquivo or imagem()}, format="multipart")

    def config(self, **dados):
        return self.client.patch("/api/vitrine/", dados, format="json")

    def marcar(self, servicos, valor=True):
        return self.client.post(SERVICOS, {"ids": [s.pk for s in servicos], "valor": valor}, format="json")

    def assert_code(self, r, status, code):
        self.assertEqual((r.status_code, r.data.get("code")), (status, code), r.data)


class PlanoTest(BaseVitrine):
    def test_gratis_recebe_403_plano_em_tudo(self):
        loja = self.lojas["gratis"]
        produto = self.produtos(loja, 1)[0]
        servico = Servico.objects.create(loja=loja, nome="Limpeza")
        self.entrar("gratis")
        um = f"{PRODUTOS}{produto.pk}/"
        respostas = [
            self.client.get("/api/vitrine/"), self.client.patch("/api/vitrine/", {"sobre": "x"}, format="json"),
            self.client.get(PRODUTOS), self.criar(), self.client.get(um),
            self.client.put(um, {"nome": "x"}, format="json"), self.client.patch(um, {"nome": "x"}, format="json"),
            self.client.delete(um), self.enviar_foto(produto), self.client.delete(f"{um}foto/"),
            self.client.get(SERVICOS), self.marcar([servico]),
            self.config(cor_topo="#112233"), self.config(logo_fundo_branco=True), self.enviar_capa(), self.client.delete(CAPA),
        ]
        for i, r in enumerate(respostas):
            with self.subTest(i=i):
                self.assert_plano(r)
        self.assertEqual(ProdutoVitrine.objects.get().nome, produto.nome)
        self.assertEqual(itens_visiveis_vitrine(loja), [])

    def test_basico_30_itens_e_o_31o_bloqueado(self):
        self.entrar("basico")
        for i in range(30):
            self.assertEqual(self.criar().status_code, 201, i)
        self.assert_code(self.criar(), 403, "limite_itens_vitrine")
        # Oculto não conta; para mostrar, precisa de vaga.
        oculto = self.criar(mostrar=False)
        self.assertEqual(oculto.status_code, 201)
        url = f"{PRODUTOS}{oculto.data['id']}/"
        self.assert_code(self.client.patch(url, {"mostrar": True}, format="json"), 403, "limite_itens_vitrine")
        self.assertEqual(self.client.patch(url, {"nome": "Novo"}, format="json").status_code, 200)
        visivel = ProdutoVitrine.objects.filter(mostrar=True).first()
        self.client.patch(f"{PRODUTOS}{visivel.pk}/", {"mostrar": False}, format="json")
        self.assertEqual(self.client.patch(url, {"mostrar": True}, format="json").status_code, 200)

    def test_marcar_servico_conta_como_item_e_o_lote_e_tudo_ou_nada(self):
        loja = self.lojas["basico"]
        self.produtos(loja, 28)
        servicos = [Servico.objects.create(loja=loja, nome=f"S{i}") for i in range(3)]
        self.entrar("basico")
        self.assert_code(self.marcar(servicos), 403, "limite_itens_vitrine")
        self.assertFalse(Servico.objects.filter(na_vitrine=True).exists())
        r = self.marcar(servicos[:2])
        self.assertEqual([s["na_vitrine"] for s in r.data], [True, True, False])
        self.assertEqual(self.marcar(servicos[:2]).status_code, 200)  # já marcados não gastam vaga
        self.assert_code(self.criar(), 403, "limite_itens_vitrine")
        self.assertEqual(self.marcar(servicos, False).status_code, 200)
        self.assertEqual(self.criar().status_code, 201)

    def test_servico_reativado_sem_vaga_sai_da_vitrine(self):
        loja = self.lojas["basico"]
        com_vaga, sem_vaga = (Servico.objects.create(loja=loja, nome=n, ativo=False, na_vitrine=True) for n in "AB")
        self.produtos(loja, 29)
        self.entrar("basico")
        for s, esperado in ((com_vaga, True), (sem_vaga, False)):
            r = self.client.patch(f"/api/servicos/{s.pk}/", {"ativo": True}, format="json")
            self.assertEqual(r.status_code, 200)
            s.refresh_from_db()
            self.assertEqual((s.ativo, s.na_vitrine), (True, esperado))
        # Editar sem reativar não mexe na marcação.
        self.client.patch(f"/api/servicos/{com_vaga.pk}/", {"preco": "10.00"}, format="json")
        com_vaga.refresh_from_db()
        self.assertTrue(com_vaga.na_vitrine)

    def _limite_de_fotos(self, plano, limite):
        loja = self.lojas[plano]
        produtos = self.produtos(loja, limite + 1 if plano == "completo" else 30, com_foto=limite - 1)
        self.entrar(plano)
        ultimo, extra = produtos[limite - 1], produtos[limite]
        self.assertEqual(self.enviar_foto(ultimo).status_code, 200)
        self.assert_code(self.enviar_foto(extra), 403, "limite_fotos_vitrine")
        self.assertEqual(self.enviar_foto(ultimo).status_code, 200)  # trocar não gasta vaga
        self.assertEqual(self.client.delete(f"{PRODUTOS}{ultimo.pk}/foto/").status_code, 200)
        self.assertEqual(self.enviar_foto(extra).status_code, 200)

    def test_basico_20_fotos_e_a_21a_bloqueada(self):
        self._limite_de_fotos("basico", 20)

    def test_completo_80_fotos_e_a_81a_bloqueada(self):
        self._limite_de_fotos("completo", 80)

    def test_completo_sem_limite_de_itens(self):
        self.produtos(self.lojas["completo"], 200)
        self.entrar("completo")
        self.assertEqual(self.criar().status_code, 201)
        self.assertEqual(len(itens_visiveis_vitrine(self.lojas["completo"])), 201)
        self.assertEqual(self.client.get("/api/vitrine/").data["uso"]["itens"],
                         {"usados": 201, "limite": None, "restantes": None})

    def test_loja_como_a_do_arthur_tem_vitrine(self):
        loja = Loja.objects.create(nome="Antiga", slug="antiga", telefone="86999990000", **COMO_ANTES_DOS_PLANOS)
        admin = Usuario.objects.create_user("admin_ant", password=SENHA, loja=loja, cargo="admin")
        self.client.force_authenticate(user=admin)
        self.assertEqual(self.criar().status_code, 201)
        self.assertEqual(self.client.patch("/api/vitrine/", {"publicada": True}, format="json").status_code, 200)
        self.assertEqual(self.client.get("/api/vitrine/").data["uso"]["fotos"]["limite"], 80)

    def test_resumo_dos_comandos(self):
        self.produtos(self.lojas["basico"], 3, com_foto=2)
        self.assertIn("Vitrine: 3 de 30 itens, 2 de 20 fotos", planos.resumo_da_loja(self.lojas["basico"]))
        self.assertIn("Vitrine: não incluída no plano", planos.resumo_da_loja(self.lojas["gratis"]))
        self.assertIn("Vitrine: 0 (sem limite) itens, 0 de 80 fotos", planos.resumo_da_loja(self.lojas["completo"]))

    def test_contagem_acontece_dentro_da_trava_da_loja(self):
        original, chamadas = planos.uso_vitrine, []

        def espiao(loja):
            chamadas.append((connection.in_atomic_block, any('FROM "core_loja"' in q["sql"] for q in ctx.captured_queries)))
            return original(loja)

        produto = self.produtos(self.lojas["basico"], 1)[0]
        servico = Servico.objects.create(loja=self.lojas["basico"], nome="S")
        self.entrar("basico")
        for acao in (self.criar, lambda: self.enviar_foto(produto), lambda: self.marcar([servico])):
            with CaptureQueriesContext(connection) as ctx, mock.patch("core.planos.uso_vitrine", side_effect=espiao):
                self.assertIn(acao().status_code, (200, 201))
        self.assertEqual(chamadas, [(True, True)] * 3)


class ItensVisiveisTest(BaseVitrine):
    def test_baixar_de_plano_nao_apaga_e_corta_em_30_itens_e_20_fotos(self):
        loja = self.lojas["completo"]
        self.produtos(loja, 50, com_foto=40)
        loja.plano = "basico"
        loja.save()
        itens = itens_visiveis_vitrine(loja)
        self.assertEqual([i["nome"] for i in itens], [f"Produto {i:03d}" for i in range(30)])
        self.assertEqual([bool(i["foto"]) for i in itens], [True] * 20 + [False] * 10)
        self.assertEqual(ProdutoVitrine.objects.filter(loja=loja).count(), 50)
        self.assertEqual(ProdutoVitrine.objects.filter(loja=loja).exclude(foto="").count(), 40)
        # Acima do limite: cria e envia foto nova, não; edita, sim.
        self.entrar("completo")
        self.assert_code(self.criar(), 403, "limite_itens_vitrine")
        primeiro = ProdutoVitrine.objects.filter(loja=loja).first()
        r = self.client.patch(f"{PRODUTOS}{primeiro.pk}/", {"esgotado": True}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get("/api/vitrine/").data["uso"]["itens"], {"usados": 50, "limite": 30, "restantes": 0})

    def test_ordem_precos_e_o_que_fica_de_fora(self):
        loja = self.lojas["basico"]
        for nome, campos in (("Sem categoria", {}), ("Zíper", {"categoria": "Ácessorios"}),
                             ("água", {"categoria": "acessorios", "preco": "5.00"}),
                             ("Tela", {"categoria": "Telas", "destaque": True}), ("Oculto", {"mostrar": False})):
            ProdutoVitrine.objects.create(loja=loja, nome=nome, **campos)
        Servico.objects.create(loja=loja, nome="Limpeza", preco=0, na_vitrine=True)
        Servico.objects.create(loja=loja, nome="Troca", preco=80, na_vitrine=True)
        Servico.objects.create(loja=loja, nome="Inativo", ativo=False, na_vitrine=True)
        Servico.objects.create(loja=loja, nome="Não marcado")
        ProdutoVitrine.objects.create(loja=self.lojas["completo"], nome="De outra loja")
        itens = itens_visiveis_vitrine(loja)
        self.assertEqual([i["nome"] for i in itens],
                         ["Tela", "água", "Zíper", "Limpeza", "Troca", "Sem categoria"])
        self.assertEqual([i["preco"] for i in itens], [None, 5, None, None, 80, None])


class FotoTest(BaseVitrine):
    def setUp(self):
        super().setUp()
        self.produto = self.produtos(self.lojas["basico"], 1)[0]
        self.entrar("basico")

    def caminho(self):
        self.produto.refresh_from_db()
        return Path(MEDIA_TEMP) / self.produto.foto.name

    def test_foto_grande_vira_webp_ate_800_sem_exif_e_na_rotacao_certa(self):
        exif = Image.Exif()
        exif[0x0112] = 6  # girada 90 graus
        exif.get_ifd(0x8825).update({1: "S", 2: (5.0, 5.0, 0.0)})  # GPS
        r = self.enviar_foto(self.produto, imagem((2000, 1000), exif=exif.tobytes(), icc_profile=b"perfil"))
        self.assertEqual(r.status_code, 200, r.data)
        self.assertRegex(r.data["foto"], r"^/media/vitrine/[0-9a-f]{16}/[0-9a-f]{32}\.webp$")
        conteudo = self.caminho().read_bytes()
        with Image.open(BytesIO(conteudo)) as img:
            self.assertEqual((img.format, img.size), ("WEBP", (400, 800)))
            self.assertEqual(dict(img.getexif()), {})
        for marca in (b"EXIF", b"XMP ", b"ICCP"):
            self.assertNotIn(marca, conteudo)

    def test_png_e_webp_aceitos_com_transparencia(self):
        for formato in ("PNG", "WEBP"):
            with self.subTest(formato=formato):
                arquivo = imagem((900, 10), formato, f"f.{formato.lower()}", "RGBA", (255, 0, 0, 0))
                self.assertEqual(self.enviar_foto(self.produto, arquivo).status_code, 200)
                with Image.open(self.caminho()) as img:
                    self.assertEqual((img.mode, img.width), ("RGBA", 800))

    def test_recusas(self):
        casos = {
            "texto com .jpg": (SimpleUploadedFile("foto.jpg", b"isto nao e uma imagem"), "Envie uma foto válida"),
            "GIF com .jpg": (imagem(formato="GIF", nome="foto.jpg"), "Envie uma foto válida"),
            "cortada": (SimpleUploadedFile("foto.jpg", imagem((500, 500)).read()[:700]), "Envie uma foto válida"),
            "HEIC": (SimpleUploadedFile("foto.jpg", b"\0\0\0\x18ftypheic" + b"\0" * 40), "envie em JPG ou PNG"),
            "mais de 8 MB": (SimpleUploadedFile("foto.jpg", b"\0" * (8 * 1024 * 1024 + 1)), "8 MB"),
            "mais de 40 MP": (imagem((6500, 6400), "PNG", modo="L"), "40 megapixels"),
        }
        for caso, (arquivo, mensagem) in casos.items():
            with self.subTest(caso=caso):
                r = self.enviar_foto(self.produto, arquivo)
                self.assertEqual(r.status_code, 400)
                self.assertIn(mensagem, str(r.data["foto"]))
        r = self.client.post(f"{PRODUTOS}{self.produto.pk}/foto/", {}, format="multipart")
        self.assertEqual(r.status_code, 400)
        self.produto.refresh_from_db()
        self.assertFalse(self.produto.foto)

    def test_arquivo_antigo_apagado_so_depois_do_commit(self):
        self.enviar_foto(self.produto)
        primeira = self.caminho()
        with self.captureOnCommitCallbacks() as pendentes:
            self.enviar_foto(self.produto)
        self.assertTrue(primeira.exists())  # antes do commit, continua lá
        for apagar in pendentes:
            apagar()
        segunda = self.caminho()
        self.assertNotEqual(primeira, segunda)
        self.assertEqual((primeira.exists(), segunda.exists()), (False, True))

        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.delete(f"{PRODUTOS}{self.produto.pk}/foto/")
        self.assertIsNone(r.data["foto"])
        self.assertFalse(segunda.exists())

    def test_excluir_produto_ou_loja_apaga_o_arquivo(self):
        self.enviar_foto(self.produto)
        arquivo = self.caminho()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.delete(f"{PRODUTOS}{self.produto.pk}/").status_code, 204)
        self.assertFalse(arquivo.exists())

        loja = Loja.objects.create(nome="Sai", plano="basico")
        produto = ProdutoVitrine.objects.create(loja=loja, nome="x", foto=ContentFile(b"x", name="x.webp"))
        arquivo = Path(MEDIA_TEMP) / produto.foto.name
        self.assertTrue(arquivo.exists())
        with self.captureOnCommitCallbacks(execute=True):
            loja.delete()
        self.assertFalse(arquivo.exists())

    def test_erro_ao_gravar_nao_perde_a_antiga_nem_deixa_orfao(self):
        self.enviar_foto(self.produto)
        antiga = self.caminho()
        antes = set(antiga.parent.iterdir())
        with mock.patch.object(ProdutoVitrine, "save", side_effect=RuntimeError("banco fora")), \
                self.captureOnCommitCallbacks(execute=True), self.assertRaises(RuntimeError):
            self.enviar_foto(self.produto)
        self.assertEqual(set(antiga.parent.iterdir()), antes)
        self.assertEqual(self.caminho(), antiga)

    def test_foto_nao_entra_pelo_crud(self):
        self.client.patch(f"{PRODUTOS}{self.produto.pk}/", {"foto": "vitrine/outra.webp"}, format="json")
        self.produto.refresh_from_db()
        self.assertFalse(self.produto.foto)


class AparenciaTest(BaseVitrine):
    """Cor do topo, capa e fundo da logo: só o plano Completo edita."""

    def setUp(self):
        super().setUp()
        self.loja = self.lojas["completo"]
        self.entrar("completo")

    def vitrine(self):
        return Vitrine.objects.get(loja=self.loja)

    def caminho(self):
        return Path(MEDIA_TEMP) / self.vitrine().capa.name

    def test_completo_grava_e_volta_ao_padrao(self):
        r = self.config(cor_topo="#1a2B3c", logo_fundo_branco=True)
        self.assertEqual((r.status_code, r.data["cor_topo"], r.data["logo_fundo_branco"]), (200, "#1a2B3c", True))
        r = self.enviar_capa()
        self.assertEqual(r.status_code, 200, r.data)
        self.assertRegex(r.data["capa"], r"^/media/vitrine/[0-9a-f]{16}/[0-9a-f]{32}\.webp$")
        self.assertEqual((r.data["cor_topo"], self.client.get("/api/vitrine/").data), ("#1a2B3c", r.data))
        r = self.config(cor_topo="", logo_fundo_branco=False)
        self.assertEqual((r.status_code, r.data["cor_topo"], r.data["logo_fundo_branco"]), (200, "", False))
        self.assertFalse(Vitrine.objects.exclude(loja=self.loja).exists())

    def test_cor_invalida_recusada(self):
        self.config(cor_topo="#112233")
        for cor in ("javascript:alert(1)", "url(x)", "url(//a)", "#GGG", "#GGGGGG", "#123", "#12345678", "112233", "red",
                    "#11223;", "}a{b:c", None, 123456, ["#112233"]):
            with self.subTest(cor=cor):
                r = self.config(cor_topo=cor)
                self.assertEqual(r.status_code, 400)
                self.assertIn("cor_topo", r.data)
        self.assertEqual(self.config(logo_fundo_branco="talvez").status_code, 400)
        self.assertEqual(self.vitrine().cor_topo, "#112233")

    def test_capa_grande_vira_webp_1600x600_sem_exif_na_rotacao_certa(self):
        # Depois de girar: faixa vermelha em cima, verde no meio e azul embaixo. O corte central só deixa a verde.
        deitada = Image.new("RGB", (3000, 2000), (0, 255, 0))
        deitada.paste((255, 0, 0), (0, 0, 800, 2000))
        deitada.paste((0, 0, 255), (2200, 0, 3000, 2000))
        exif = Image.Exif()
        exif[0x0112] = 6  # girada 90 graus
        exif.get_ifd(0x8825).update({1: "S", 2: (5.0, 5.0, 0.0)})  # GPS
        buf = BytesIO()
        deitada.save(buf, "JPEG", exif=exif.tobytes(), icc_profile=b"perfil")
        r = self.enviar_capa(SimpleUploadedFile("capa.jpg", buf.getvalue()))
        self.assertEqual(r.status_code, 200, r.data)
        conteudo = self.caminho().read_bytes()
        with Image.open(BytesIO(conteudo)) as img:
            self.assertEqual((img.format, img.size, dict(img.getexif())), ("WEBP", (1600, 600), {}))
            for ponto in ((5, 5), (800, 300), (1595, 595)):
                vermelho, verde, azul = img.convert("RGB").getpixel(ponto)
                self.assertTrue(verde > 200 and vermelho < 60 and azul < 60, (ponto, vermelho, verde, azul))
        for marca in (b"EXIF", b"XMP ", b"ICCP"):
            self.assertNotIn(marca, conteudo)

    def test_tamanhos_da_capa(self):
        # Sempre na proporção 8:3, sem ampliar a imagem pequena.
        for original, esperado in (((1600, 600), (1600, 600)), ((4000, 700), (1600, 600)), ((700, 3000), (700, 262)),
                                   ((800, 300), (800, 300)), ((2000, 300), (800, 300)), ((1, 1), (1, 1))):
            with self.subTest(original=original):
                self.assertEqual(self.enviar_capa(imagem(original, "PNG", "c.png")).status_code, 200)
                with Image.open(self.caminho()) as img:
                    self.assertEqual(img.size, esperado)
        self.assertEqual(self.enviar_capa(imagem((900, 400), "PNG", "c.png", "RGBA", (255, 0, 0, 0))).status_code, 200)
        with Image.open(self.caminho()) as img:
            self.assertEqual(img.mode, "RGBA")

    def test_capa_recusas(self):
        casos = {
            "texto com .jpg": (SimpleUploadedFile("capa.jpg", b"isto nao e uma imagem"), "Envie uma imagem válida"),
            "GIF com .jpg": (imagem(formato="GIF"), "Envie uma imagem válida"),
            "cortada": (SimpleUploadedFile("capa.jpg", imagem((500, 500)).read()[:700]), "Envie uma imagem válida"),
            "HEIC": (SimpleUploadedFile("capa.jpg", b"\0\0\0\x18ftypheic" + b"\0" * 40), "envie em JPG ou PNG"),
            "mais de 8 MB": (SimpleUploadedFile("capa.jpg", b"\0" * (8 * 1024 * 1024 + 1)), "8 MB"),
            "mais de 40 MP": (imagem((6500, 6400), "PNG", modo="L"), "40 megapixels"),
        }
        for caso, (arquivo, mensagem) in casos.items():
            with self.subTest(caso=caso):
                r = self.enviar_capa(arquivo)
                self.assertEqual(r.status_code, 400)
                self.assertIn(mensagem, str(r.data["capa"]))
        self.assertEqual(self.client.post(CAPA, {}, format="multipart").status_code, 400)
        self.assertFalse(Vitrine.objects.exists())

    def test_capa_nao_entra_pelo_patch(self):
        self.assertIsNone(self.config(capa="vitrine/outra.webp").data["capa"])

    def test_arquivo_antigo_apagado_so_depois_do_commit(self):
        self.enviar_capa()
        primeira = self.caminho()
        with self.captureOnCommitCallbacks() as pendentes:
            self.enviar_capa()
        self.assertTrue(primeira.exists())  # antes do commit, continua lá
        for apagar in pendentes:
            apagar()
        segunda = self.caminho()
        self.assertNotEqual(primeira, segunda)
        self.assertEqual((primeira.exists(), segunda.exists()), (False, True))
        for _ in range(2):  # remover de novo não dá erro
            with self.captureOnCommitCallbacks(execute=True):
                r = self.client.delete(CAPA)
            self.assertEqual((r.status_code, r.data["capa"]), (200, None))
        self.assertFalse(segunda.exists())

    def test_excluir_vitrine_ou_loja_apaga_o_arquivo(self):
        for excluir in (lambda: self.vitrine().delete(), lambda: Loja.objects.get(pk=self.loja.pk).delete()):
            self.entrar("completo")
            self.assertEqual(self.enviar_capa().status_code, 200)
            arquivo = self.caminho()
            self.assertTrue(arquivo.exists())
            with self.captureOnCommitCallbacks(execute=True):
                excluir()
            self.assertFalse(arquivo.exists())

    def test_erro_ao_gravar_nao_perde_a_antiga_nem_deixa_orfao(self):
        self.enviar_capa()
        antiga = self.caminho()
        antes = set(antiga.parent.iterdir())
        with mock.patch.object(Vitrine, "save", side_effect=RuntimeError("banco fora")), \
                self.captureOnCommitCallbacks(execute=True), self.assertRaises(RuntimeError):
            self.enviar_capa()
        self.assertEqual((set(antiga.parent.iterdir()), self.caminho()), (antes, antiga))

    def test_capa_nao_conta_no_limite_de_fotos(self):
        produtos = self.produtos(self.loja, 80, com_foto=79)
        self.assertEqual(self.enviar_capa().data["uso"]["fotos"], {"usados": 79, "limite": 80, "restantes": 1})
        self.assertEqual(self.enviar_foto(produtos[79]).status_code, 200)
        self.assertEqual(self.enviar_capa().status_code, 200)  # sem vaga de foto, a capa ainda troca

    def test_basico_recebe_403_plano_e_nada_muda(self):
        self.entrar("basico")
        for r in (self.config(cor_topo="#112233"), self.config(cor_topo="lixo"), self.config(logo_fundo_branco=True),
                  self.config(sobre="Centro", cor_topo="#112233"), self.enviar_capa(), self.client.delete(CAPA)):
            self.assert_plano(r)
        self.assertFalse(Vitrine.objects.exists())
        r = self.config(sobre="Centro")  # o resto da vitrine continua editável
        self.assertEqual((r.status_code, r.data["sobre"]), (200, "Centro"))
        r = self.client.get("/api/vitrine/")
        self.assertEqual((r.data["cor_topo"], r.data["capa"], r.data["logo_fundo_branco"]), ("", None, False))

    def test_cair_para_o_basico_nao_perde_nada(self):
        self.config(cor_topo="#112233", logo_fundo_branco=True)
        self.enviar_capa()
        capa, arquivo = self.vitrine().capa.name, self.caminho()
        Loja.objects.filter(pk=self.loja.pk).update(plano="basico")
        self.entrar("completo")  # o mesmo administrador, agora no Básico
        with self.captureOnCommitCallbacks(execute=True):
            for r in (self.config(cor_topo=""), self.config(logo_fundo_branco=False), self.enviar_capa(), self.client.delete(CAPA)):
                self.assert_plano(r)
            self.assertEqual(self.config(sobre="Centro").status_code, 200)
        v = self.vitrine()
        self.assertEqual((v.cor_topo, v.logo_fundo_branco, v.capa.name, arquivo.exists()), ("#112233", True, capa, True))
        self.assertEqual(self.client.get("/api/vitrine/").data["capa"], f"/media/{capa}")


class WhatsappTest(SimpleTestCase):
    def test_normalizar(self):
        casos = {
            "(86) 99999-0000": "5586999990000", "086 99999-0000": "5586999990000", "+55 86 99999-0000": "5586999990000",
            "0055 86 99999 0000": "5586999990000", "8633330000": "558633330000", "558633330000": "558633330000",
            "(55) 99999-0000": "5555999990000",  # DDD 55 (RS), sem o país
            "": None, None: None, "99999-0000": None, "abc": None, "1 305 555 01234": None,
            "5508633330000": None, "55869999900001": None,
        }
        for entrada, esperado in casos.items():
            with self.subTest(entrada=entrada):
                self.assertEqual(normalizar_whatsapp(entrada), esperado)


class ConfiguracaoTest(BaseVitrine):
    def setUp(self):
        super().setUp()
        self.loja = self.lojas["basico"]
        self.entrar("basico")

    def patch(self, **dados):
        self.entrar("basico")
        return self.client.patch("/api/vitrine/", dados, format="json")

    def test_get_mostra_padroes_sem_gravar(self):
        r = self.client.get("/api/vitrine/")
        self.assertEqual(r.data, {
            "publicada": False, "whatsapp": "", "saudacao": "", "sobre": "", "whatsapp_efetivo": None, "link": None,
            "cor_topo": "", "capa": None, "logo_fundo_branco": False,
            "uso": {"itens": {"usados": 0, "limite": 30, "restantes": 30},
                    "fotos": {"usados": 0, "limite": 20, "restantes": 20}}})
        self.assertFalse(Vitrine.objects.exists())

    @override_settings(VITRINE_URL_BASE="https://exemplo.test")
    def test_publicar_exige_apelido_e_whatsapp(self):
        self.assert_code(self.patch(publicada=True), 400, "sem_apelido")
        Loja.objects.filter(pk=self.loja.pk).update(slug="lojab", telefone="123")
        self.assert_code(self.patch(publicada=True), 400, "whatsapp_vitrine")
        self.assertFalse(Vitrine.objects.exists())
        self.assert_code(self.patch(whatsapp="123"), 400, "whatsapp_vitrine")
        r = self.patch(publicada=True, whatsapp="(86) 98888-0000", saudacao="Oi!")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual((r.data["whatsapp"], r.data["link"]), ("5586988880000", "https://exemplo.test/lojab"))
        # No ar, não dá para ficar sem número; despublicada, dá.
        self.assert_code(self.patch(whatsapp=""), 400, "whatsapp_vitrine")
        self.assertEqual(Vitrine.objects.get().whatsapp, "5586988880000")
        self.assertEqual(self.patch(whatsapp="", publicada=False).status_code, 200)

    def test_sem_whatsapp_usa_o_telefone_da_loja(self):
        Loja.objects.filter(pk=self.loja.pk).update(slug="lojab", telefone="(86) 99999-0000")
        r = self.patch(publicada=True)
        self.assertEqual((r.status_code, r.data["whatsapp"], r.data["whatsapp_efetivo"]), (200, "", "5586999990000"))

    def test_tamanhos(self):
        self.assertEqual(self.patch(saudacao="x" * 151).status_code, 400)
        self.assertEqual(self.patch(sobre="x" * 301).status_code, 400)
        self.assertEqual(self.criar(nome="x" * 81).status_code, 400)
        self.assertEqual(self.criar(preco="-1").status_code, 400)


class AcessoTest(BaseVitrine):
    def test_uma_loja_nao_ve_nem_edita_a_outra(self):
        outra = self.lojas["completo"]
        produto = self.produtos(outra, 1, com_foto=1)[0]
        servico = Servico.objects.create(loja=outra, nome="Da outra")
        self.entrar("basico")
        self.assertEqual(self.client.get(PRODUTOS).data["count"], 0)
        self.assertEqual(self.client.get(SERVICOS).data, [])
        url = f"{PRODUTOS}{produto.pk}/"
        for r in (self.client.get(url), self.client.patch(url, {"nome": "x"}, format="json"), self.client.delete(url),
                  self.enviar_foto(produto), self.client.delete(f"{url}foto/")):
            self.assertEqual(r.status_code, 404)
        self.assertEqual(self.marcar([servico]).status_code, 400)
        servico.refresh_from_db()
        produto.refresh_from_db()
        self.assertFalse(servico.na_vitrine)
        self.assertEqual((produto.nome, bool(produto.foto)), ("Produto 000", True))
        self.assertEqual(self.client.get("/api/vitrine/").data["uso"]["itens"]["usados"], 0)

    def test_marcar_servicos_recusa_entrada_invalida(self):
        inativo = Servico.objects.create(loja=self.lojas["basico"], nome="I", ativo=False)
        self.entrar("basico")
        for corpo in ({}, [], {"ids": [], "valor": True}, {"ids": ["1"], "valor": True}, {"ids": [True], "valor": True},
                      {"ids": [2 ** 70], "valor": True}, {"ids": [inativo.pk], "valor": True},
                      {"ids": [inativo.pk], "valor": "sim"}):
            with self.subTest(corpo=corpo):
                self.assertEqual(self.client.post(SERVICOS, corpo, format="json").status_code, 400)

    def test_admin_recebe_vitrine_editar_e_os_outros_so_se_o_admin_der(self):
        for plano, esperado in (("gratis", False), ("basico", True), ("completo", True)):
            self.assertEqual(self.admins[plano].funcoes, [])  # nada gravado: vem do catálogo
            self.assertEqual(self.admins[plano].pode("vitrine.editar"), esperado)
        for lista in MODELOS.values():
            self.assertNotIn("vitrine.editar", lista)
        produto = self.produtos(self.lojas["completo"], 1)[0]
        atendente = Usuario.objects.create_user("atend", password=SENHA, loja=self.lojas["completo"], cargo="atendente",
                                                funcoes=MODELOS["atendente"])
        self.client.force_authenticate(user=atendente)
        um = f"{PRODUTOS}{produto.pk}/"
        for r in (self.client.get("/api/vitrine/"), self.client.patch("/api/vitrine/", {}, format="json"),
                  self.client.get(PRODUTOS), self.criar(), self.client.get(um), self.client.put(um, {}, format="json"),
                  self.client.patch(um, {}, format="json"), self.client.delete(um), self.enviar_foto(produto),
                  self.client.delete(f"{um}foto/"), self.client.get(SERVICOS), self.marcar([]),
                  self.config(cor_topo="#112233"), self.enviar_capa(), self.client.delete(CAPA)):
            self.assertEqual(r.status_code, 403)
            self.assertNotIn("code", r.data)
        atendente.funcoes = [*atendente.funcoes, "vitrine.editar"]
        atendente.save()
        self.assertEqual(self.criar().status_code, 201)

    def test_sem_login_401(self):
        for url in ("/api/vitrine/", PRODUTOS, SERVICOS):
            self.assertEqual(self.client.get(url).status_code, 401)
        self.assertEqual((self.enviar_capa().status_code, self.client.delete(CAPA).status_code), (401, 401))


@unittest.skipUnless(connection.vendor == "postgresql", "concorrência real só no PostgreSQL (o SQLite ignora select_for_update)")
class ConcorrenciaTest(TransactionTestCase):
    def test_duas_criacoes_simultaneas_nao_passam_do_limite(self):
        loja = Loja.objects.create(nome="Concorrência", plano="basico")
        admin = Usuario.objects.create_user("admin_conc", password=SENHA, loja=loja, cargo="admin")
        ProdutoVitrine.objects.bulk_create([ProdutoVitrine(loja=loja, nome=str(i)) for i in range(29)])
        largada, resultados = threading.Barrier(2), []

        def criar():
            try:
                c = APIClient()
                c.force_authenticate(user=admin)
                largada.wait()
                resultados.append(c.post(PRODUTOS, {"nome": "x"}, format="json").status_code)
            finally:
                connection.close()

        threads = [threading.Thread(target=criar) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(resultados), [201, 403])


class MigracaoVitrineTest(TransactionTestCase):
    """A 0019 só adiciona: aplicada num banco com dados, nada muda."""
    antes = [("core", "0018_usomensalos")]
    depois = [("core", "0019_vitrine")]

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.antes)
        apps = executor.loader.project_state(self.antes).apps
        loja = apps.get_model("core", "Loja").objects.create(nome="Antiga", slug="antiga", plano="completo",
                                                             limite_os_mes=0, limite_usuarios=0)
        apps.get_model("core", "Usuario").objects.create(username="adm", loja=loja, cargo="admin")
        apps.get_model("core", "Servico").objects.create(loja=loja, nome="Limpeza", preco=50)
        self.linhas = self.ler(apps)

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    @staticmethod
    def ler(apps):
        return {m: list(apps.get_model("core", m).objects.values()) for m in ("Loja", "Usuario", "Servico")}

    def test_aplica_em_banco_com_dados(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(self.depois)
        apps = executor.loader.project_state(self.depois).apps
        depois = self.ler(apps)
        self.assertEqual([s.pop("na_vitrine") for s in depois["Servico"]], [False])
        self.assertEqual(depois, self.linhas)
        self.assertEqual(apps.get_model("core", "Vitrine").objects.count(), 0)
        admin = Usuario.objects.get(username="adm")
        self.assertTrue(admin.pode("vitrine.editar"))


class MigracaoVisualTest(TransactionTestCase):
    """A 0020 só adiciona: a vitrine que já existe fica igual, com a aparência padrão."""
    antes = [("core", "0019_vitrine")]
    depois = [("core", "0020_vitrine_visual")]

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_aplica_em_banco_com_dados(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.antes)
        apps = executor.loader.project_state(self.antes).apps
        loja = apps.get_model("core", "Loja").objects.create(nome="Antiga", slug="antiga", plano="completo")
        apps.get_model("core", "Vitrine").objects.create(loja=loja, publicada=True, whatsapp="5586999990000", sobre="Centro")
        linha = apps.get_model("core", "Vitrine").objects.values().get()
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(self.depois)
        nova = executor.loader.project_state(self.depois).apps.get_model("core", "Vitrine").objects.values().get()
        novos = [nova.pop("cor_topo"), nova.pop("capa") or None, nova.pop("logo_fundo_branco")]
        self.assertEqual((novos, nova), (["", None, False], linha))
