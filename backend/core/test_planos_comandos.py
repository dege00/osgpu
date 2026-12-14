"""Etapa 5 dos planos: trocar plano e limites pelo admin do Django e pelos comandos."""
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from . import planos
from .admin import AJUDA_LIMITES
from .models import Loja, Usuario

SENHA = "SenhaForte123"


def configurar(loja, *args):
    out = StringIO()
    call_command("configurar_loja", "--loja-id", str(loja.pk), *args, stdout=out)
    return out.getvalue()


def estado(loja):
    loja.refresh_from_db()
    return loja.plano, loja.limite_os_mes, loja.limite_usuarios, loja.slug


class ConfigurarLojaPlanoTest(TestCase):
    def setUp(self):
        self.loja = Loja.objects.create(nome="Loja Teste", plano="gratis", slug="lojateste")

    def test_muda_plano_e_limites(self):
        saida = configurar(self.loja, "--plano", "basico", "--limite-os", "25", "--limite-usuarios", "4")
        self.assertEqual(estado(self.loja), ("basico", 25, 4, "lojateste"))
        self.assertIn("plano, limite-os, limite-usuarios", saida)
        self.assertEqual(planos.limite_os_mes(self.loja), 25)
        self.assertEqual(planos.limite_usuarios(self.loja), 4)

    def test_limite_0_vira_sem_limite(self):
        configurar(self.loja, "--limite-os", "0", "--limite-usuarios", "0")
        self.assertEqual(estado(self.loja), ("gratis", 0, 0, "lojateste"))
        self.assertIsNone(planos.limite_os_mes(self.loja))
        self.assertIsNone(planos.limite_usuarios(self.loja))

    def test_plano_invalido_nao_altera_nada(self):
        antes = estado(self.loja)
        with self.assertRaisesMessage(CommandError, 'Plano inválido: "premium". Use um destes: gratis, basico, completo.'):
            configurar(self.loja, "--plano", "premium", "--limite-os", "50", "--slug", "outroapelido")
        self.assertEqual(estado(self.loja), antes)

    def test_limite_invalido_nao_altera_nada(self):
        antes = estado(self.loja)
        for valor in ("-1", "abc"):
            with self.subTest(valor=valor), self.assertRaises(CommandError):
                configurar(self.loja, "--plano", "completo", "--limite-os", valor)
        with self.assertRaises(CommandError):  # via call_command com kwargs (sem argparse)
            call_command("configurar_loja", loja_id=self.loja.pk, plano="completo", limite_usuarios=-3, stdout=StringIO())
        self.assertEqual(estado(self.loja), antes)

    def test_sem_os_argumentos_novos_nada_muda_no_plano(self):
        Loja.objects.filter(pk=self.loja.pk).update(plano="completo", limite_os_mes=0, limite_usuarios=0)
        saida = configurar(self.loja, "--slug", "novoapelido", "--cor-menu", "#112233")
        self.assertEqual(estado(self.loja), ("completo", 0, 0, "novoapelido"))
        self.assertIn("configurada", saida)
        self.assertIn("Campos alterados: cor-menu.", saida)

    def test_so_um_limite_nao_mexe_no_outro(self):
        Loja.objects.filter(pk=self.loja.pk).update(limite_usuarios=7)
        configurar(self.loja, "--limite-os", "3")
        self.assertEqual(estado(self.loja), ("gratis", 3, 7, "lojateste"))

    def test_mesmo_valor_nao_conta_como_alterado(self):
        saida = configurar(self.loja, "--plano", "gratis")
        self.assertIn("Campos alterados: nenhum.", saida)

    def test_resumo_no_final(self):
        Loja.objects.filter(pk=self.loja.pk).update(limite_usuarios=0)
        saida = configurar(self.loja, "--plano", "basico")
        self.assertIn(f"Loja id {self.loja.pk}: Loja Teste", saida)
        self.assertIn("Apelido (slug): lojateste", saida)
        self.assertIn("Plano: Básico (basico)", saida)
        self.assertIn("OS por mês: sem limite (do plano)", saida)
        self.assertIn("Usuários: sem limite (exceção da loja)", saida)


class CriarLojaPlanoTest(TestCase):
    def criar(self, *args, **kw):
        out = StringIO()
        call_command("criar_loja", *args, stdout=out, **kw)
        return out.getvalue()

    def test_padrao_gratis(self):
        saida = self.criar(nome_loja="Nova", usuario="dona", nome="Dona", senha=SENHA)
        loja = Usuario.objects.get(username="dona").loja
        self.assertEqual((loja.plano, loja.limite_os_mes, loja.limite_usuarios), ("gratis", None, None))
        self.assertIn("Plano: Grátis (gratis)", saida)
        self.assertIn("OS por mês: 10 OS (do plano)", saida)
        self.assertIn("Usuários: 1 usuário(s) (do plano)", saida)
        self.assertNotIn(SENHA, saida)  # o resumo não mostra a senha informada

    def test_plano_informado(self):
        for plano in ("basico", "completo"):
            with self.subTest(plano=plano):
                self.criar("--nome-loja", f"Loja {plano}", "--usuario", f"adm_{plano}", "--nome", "Adm",
                           "--senha", SENHA, "--plano", plano)
                self.assertEqual(Usuario.objects.get(username=f"adm_{plano}").loja.plano, plano)

    def test_plano_invalido_nao_cria_nada(self):
        with self.assertRaisesMessage(CommandError, "Plano inválido"):
            self.criar(nome_loja="X", usuario="x", nome="X", senha=SENHA, plano="ouro")
        self.assertFalse(Loja.objects.filter(nome="X").exists())
        self.assertFalse(Usuario.objects.filter(username="x").exists())


class LojaAdminTest(TestCase):
    def setUp(self):
        self.root = Usuario.objects.create_superuser("root", password=SENHA)
        self.client.force_login(self.root)
        self.gratis = Loja.objects.create(nome="Loja Grátis", plano="gratis")
        self.completo = Loja.objects.create(nome="Loja Completo", plano="completo", limite_os_mes=0, limite_usuarios=0)

    def test_lista_mostra_plano_e_limites_e_filtra(self):
        r = self.client.get("/admin/core/loja/")
        self.assertEqual(r.status_code, 200)
        for coluna in ("column-plano", "column-limite_os_mes", "column-limite_usuarios"):
            self.assertContains(r, coluna)
        r = self.client.get("/admin/core/loja/?plano__exact=gratis")
        self.assertContains(r, "Loja Grátis")
        self.assertNotContains(r, "Loja Completo")

    def test_formulario_tem_campos_e_ajuda(self):
        r = self.client.get(f"/admin/core/loja/{self.gratis.pk}/change/")
        self.assertEqual(r.status_code, 200)
        for nome in ('name="plano"', 'name="limite_os_mes"', 'name="limite_usuarios"'):
            self.assertContains(r, nome)
        self.assertContains(r, AJUDA_LIMITES)

    def test_troca_plano_e_limites_pelo_admin(self):
        r = self.client.post(f"/admin/core/loja/{self.gratis.pk}/change/", {
            "nome": "Loja Grátis", "slug": "", "telefone": "", "documento": "", "endereco": "",
            "termo_garantia": "Garantia", "plano": "basico", "limite_os_mes": "", "limite_usuarios": "0",
        })
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["adminform"].form.errors)
        self.gratis.refresh_from_db()
        self.assertEqual((self.gratis.plano, self.gratis.limite_os_mes, self.gratis.limite_usuarios), ("basico", None, 0))
