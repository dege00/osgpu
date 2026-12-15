"""Etapa 1 dos planos: catálogo, limites, contagem mensal e exposição só leitura no /auth/eu/."""
from datetime import date, datetime, timedelta

from django.test import SimpleTestCase
from django.utils import timezone

from . import planos
from .models import Loja, OrdemServico, Usuario
from .tests import BaseTeste


class CatalogoTest(SimpleTestCase):
    def test_completo_tem_todos_os_recursos(self):
        self.assertEqual(set(planos.PLANOS["completo"]["recursos"]), set(planos.TODOS))

    def test_planos_so_usam_recursos_do_catalogo(self):
        for chave, plano in planos.PLANOS.items():
            with self.subTest(plano=chave):
                self.assertLessEqual(set(plano["recursos"]), set(planos.TODOS))

    def test_planos_crescem_gratis_basico_completo(self):
        gratis, basico, completo = (set(planos.PLANOS[p]["recursos"]) for p in ("gratis", "basico", "completo"))
        self.assertLess(gratis, basico)
        self.assertLess(basico, completo)

    def test_recursos_decididos(self):
        self.assertEqual(set(planos.PLANOS["gratis"]["recursos"]),
                         {"os", "clientes", "servicos", "link_cliente", "whatsapp"})
        self.assertEqual(set(planos.PLANOS["basico"]["recursos"]) - set(planos.PLANOS["gratis"]["recursos"]),
                         {"pdf", "assinatura", "estoque", "financeiro", "ajustes"})

    def test_limites_decididos(self):
        self.assertEqual({p: (v["limite_os_mes"], v["limite_usuarios"]) for p, v in planos.PLANOS.items()},
                         {"gratis": (10, 1), "basico": (None, 1), "completo": (None, 3)})

    def test_escolhas_e_padrao(self):
        self.assertEqual([c for c, _ in planos.ESCOLHAS], ["gratis", "basico", "completo"])
        self.assertEqual(planos.PLANO_PADRAO, "gratis")


class FuncoesDoPlanoTest(SimpleTestCase):
    def test_recursos_e_loja_tem(self):
        gratis, basico = Loja(plano="gratis"), Loja(plano="basico")
        self.assertEqual(planos.recursos_do_plano(Loja(plano="completo")), planos.TODOS)
        self.assertFalse(planos.loja_tem(gratis, "financeiro"))
        self.assertFalse(planos.loja_tem(gratis, "estoque"))
        self.assertTrue(planos.loja_tem(gratis, "whatsapp"))
        self.assertTrue(planos.loja_tem(basico, "financeiro"))
        self.assertFalse(planos.loja_tem(basico, "exportar"))
        self.assertFalse(planos.loja_tem(basico, "usuarios"))

    def test_recursos_na_ordem_do_catalogo(self):
        recursos = planos.recursos_do_plano(Loja(plano="basico"))
        self.assertEqual(recursos, [r for r in planos.TODOS if r in recursos])

    def test_plano_desconhecido_vale_o_gratis(self):
        loja = Loja(plano="inexistente")
        self.assertEqual(planos.recursos_do_plano(loja), planos.recursos_do_plano(Loja(plano="gratis")))
        self.assertEqual(planos.limite_os_mes(loja), 10)

    def test_limites_do_plano(self):
        self.assertEqual(planos.limite_os_mes(Loja(plano="gratis")), 10)
        self.assertIsNone(planos.limite_os_mes(Loja(plano="basico")))
        self.assertEqual(planos.limite_usuarios(Loja(plano="basico")), 1)
        self.assertEqual(planos.limite_usuarios(Loja(plano="completo")), 3)

    def test_excecao_da_loja(self):
        self.assertIsNone(planos.limite_os_mes(Loja(plano="gratis", limite_os_mes=0)))   # 0 = sem limite
        self.assertIsNone(planos.limite_usuarios(Loja(plano="completo", limite_usuarios=0)))
        self.assertEqual(planos.limite_os_mes(Loja(plano="completo", limite_os_mes=50)), 50)
        self.assertEqual(planos.limite_usuarios(Loja(plano="gratis", limite_usuarios=5)), 5)

    def test_loja_nova_nasce_gratis_sem_excecao(self):
        loja = Loja(nome="Nova")
        self.assertEqual(loja.plano, "gratis")
        self.assertIsNone(loja.limite_os_mes)
        self.assertIsNone(loja.limite_usuarios)


class ContagemMensalTest(BaseTeste):
    def _mover_para(self, os_, quando):
        OrdemServico.objects.filter(pk=os_.pk).update(criado_em=quando)

    def test_conta_so_as_os_do_mes(self):
        hoje = timezone.localdate()
        inicio_mes = timezone.make_aware(datetime.combine(hoje.replace(day=1), datetime.min.time()))
        self.criar_os()
        self._mover_para(self.criar_os(), inicio_mes)                       # primeiro instante do mês: conta
        self._mover_para(self.criar_os(), inicio_mes - timedelta(seconds=1))  # mês anterior: não conta
        self.criar_os(loja=self.outra_loja)
        self.assertEqual(planos.os_criadas_no_mes(self.loja), 2)
        self.assertEqual(planos.os_criadas_no_mes(self.outra_loja), 1)

    def test_parametro_hoje(self):
        self._mover_para(self.criar_os(), timezone.make_aware(datetime(2025, 3, 15, 12)))
        self.assertEqual(planos.os_criadas_no_mes(self.loja, hoje=date(2025, 3, 31)), 1)
        self.assertEqual(planos.os_criadas_no_mes(self.loja, hoje=date(2025, 4, 1)), 0)

    def test_uso_os_gratis_e_completo(self):
        self.criar_os()
        self.criar_os()
        self.assertEqual(planos.uso_os(self.loja), {"usadas": 2, "limite": None, "restantes": None})
        self.loja.plano, self.loja.limite_os_mes = "gratis", None  # grátis sem exceção
        self.assertEqual(planos.uso_os(self.loja), {"usadas": 2, "limite": 10, "restantes": 8})
        self.loja.limite_os_mes = 1
        self.assertEqual(planos.uso_os(self.loja), {"usadas": 2, "limite": 1, "restantes": 0})


class EuPlanoTest(BaseTeste):
    def test_eu_traz_plano_recursos_e_uso(self):
        self.criar_os()
        self.autenticar(self.atendente)
        loja = self.client.get("/api/auth/eu/").json()["loja"]
        self.assertEqual(loja["plano"], "completo")
        self.assertEqual(loja["plano_rotulo"], "Completo")
        self.assertEqual(loja["recursos"], planos.TODOS)
        self.assertEqual(loja["uso_os"], {"usadas": 1, "limite": None, "restantes": None})
        self.assertNotIn("limite_os_mes", loja)
        self.assertNotIn("limite_usuarios", loja)

    def test_eu_em_loja_gratis(self):
        Loja.objects.filter(pk=self.loja.pk).update(plano="gratis", limite_os_mes=None, limite_usuarios=None)
        self.autenticar(Usuario.objects.get(pk=self.admin.pk))  # relido do banco, como numa requisição real
        loja = self.client.get("/api/auth/eu/").json()["loja"]
        self.assertEqual(loja["plano"], "gratis")
        self.assertNotIn("financeiro", loja["recursos"])
        self.assertEqual(loja["uso_os"]["limite"], 10)

    def test_patch_eu_nao_muda_plano_nem_limites(self):
        Loja.objects.filter(pk=self.loja.pk).update(plano="completo", limite_os_mes=None, limite_usuarios=None)
        self.autenticar(Usuario.objects.get(pk=self.admin.pk))  # relido do banco, como numa requisição real
        r = self.client.patch("/api/auth/eu/", {
            "nome": "Nome Novo", "plano": "completo", "plano_rotulo": "Completo", "limite_os_mes": 0,
            "limite_usuarios": 99, "recursos": planos.TODOS, "uso_os": {"limite": None},
        }, format="json")
        self.assertEqual(r.status_code, 200)
        self.loja.refresh_from_db()
        self.assertEqual(self.loja.nome, "Nome Novo")      # o resto do PATCH continua funcionando
        self.assertEqual(self.loja.plano, "completo")
        self.assertIsNone(self.loja.limite_os_mes)
        self.assertIsNone(self.loja.limite_usuarios)
        self.assertEqual(r.json()["loja"]["plano"], "completo")

    def test_loja_criada_sem_plano_nasce_gratis(self):
        loja = Loja.objects.create(nome="Nova")
        loja.refresh_from_db()
        self.assertEqual(loja.plano, "gratis")
        self.assertIsNone(loja.limite_os_mes)
        self.assertIsNone(loja.limite_usuarios)
