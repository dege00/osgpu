"""Etapa 3 dos planos: limite mensal de OS (só bloqueia a criação)."""
import threading
import unittest
from datetime import datetime, timedelta
from unittest import mock

from django.db import connection
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from . import planos
from .models import Cliente, ItemOS, Loja, OrdemServico, UsoMensalOS, Usuario
from .test_planos_travas import SENHA, BasePlano


def inicio_do_mes():
    return timezone.make_aware(datetime.combine(timezone.localdate().replace(day=1), datetime.min.time()))


class LimiteOSTest(BasePlano):
    def cliente_de(self, plano):
        return Cliente.objects.get(loja=self.lojas[plano])

    def encher(self, plano, n):
        """Cria n OS direto no banco (como se tivessem sido abertas este mês)."""
        return [OrdemServico.objects.create(loja=self.lojas[plano], cliente=self.cliente_de(plano), defeito="x",
                                            categoria="celular", tipo_aparelho="Celular")
                for _ in range(n)]

    def criar(self, plano):
        return self.client.post("/api/os/", {"cliente": self.cliente_de(plano).id, "defeito": "Não liga",
                                             "categoria": "celular"}, format="json")

    def assert_limite(self, r, n):
        self.assertEqual(r.status_code, 403, r.data)
        self.assertEqual(r.data["code"], "limite_os")
        self.assertEqual(r.data["detail"],
                         f"Limite de {n} OS do mês atingido. Para criar mais, mude para um plano superior.")

    def test_gratis_cria_a_10a_e_bloqueia_a_11a(self):
        self.entrar("gratis")
        for i in range(10):
            self.assertEqual(self.criar("gratis").status_code, 201, f"OS {i + 1}")
        self.assert_limite(self.criar("gratis"), 10)
        self.assertEqual(OrdemServico.objects.filter(loja=self.lojas["gratis"]).count(), 10)

    def test_os_do_mes_anterior_nao_contam(self):
        # As 10 OS foram abertas no último instante do mês anterior (o contador é o daquele mês).
        with mock.patch("django.utils.timezone.now", return_value=inicio_do_mes() - timedelta(seconds=1)):
            self.encher("gratis", 10)
        self.entrar("gratis")
        self.assertEqual(self.criar("gratis").status_code, 201)

    def test_primeiro_instante_do_mes_conta(self):
        with mock.patch("django.utils.timezone.now", return_value=inicio_do_mes()):
            self.encher("gratis", 10)
        self.assertEqual(UsoMensalOS.objects.get(loja=self.lojas["gratis"]).criadas, 10)
        self.entrar("gratis")
        self.assert_limite(self.criar("gratis"), 10)

    def test_basico_e_completo_sem_limite(self):
        for plano in ("basico", "completo"):
            with self.subTest(plano=plano):
                self.encher(plano, 15)
                self.entrar(plano)
                self.assertEqual(self.criar(plano).status_code, 201)

    def test_excecao_0_sem_limite(self):
        Loja.objects.filter(pk=self.lojas["gratis"].pk).update(limite_os_mes=0)
        self.encher("gratis", 12)
        self.entrar("gratis")
        self.assertEqual(self.criar("gratis").status_code, 201)

    def test_excecao_n_respeitada(self):
        Loja.objects.filter(pk=self.lojas["completo"].pk).update(limite_os_mes=3)
        self.encher("completo", 2)
        self.entrar("completo")
        self.assertEqual(self.criar("completo").status_code, 201)
        self.assert_limite(self.criar("completo"), 3)
        Loja.objects.filter(pk=self.lojas["gratis"].pk).update(limite_os_mes=15)  # exceção acima do plano
        self.encher("gratis", 12)
        self.entrar("gratis")
        self.assertEqual(self.criar("gratis").status_code, 201)

    def test_lojas_nao_se_misturam(self):
        outra = Loja.objects.create(nome="Outra grátis", plano="gratis")
        admin_outra = Usuario.objects.create_user("admin_outra", password=SENHA, loja=outra, cargo="admin")
        Cliente.objects.create(loja=outra, nome="Cliente")
        self.encher("gratis", 10)
        self.client.force_authenticate(user=admin_outra)
        r = self.client.post("/api/os/", {"cliente": Cliente.objects.get(loja=outra).id, "defeito": "x",
                                          "categoria": "celular"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.entrar("gratis")
        self.assert_limite(self.criar("gratis"), 10)

    def test_conta_a_loja_inteira_mesmo_para_quem_nao_ve_todas(self):
        # O limite é da loja: OS de outro técnico (invisíveis para ele) também contam.
        Loja.objects.filter(pk=self.lojas["gratis"].pk).update(limite_usuarios=0)
        tec = Usuario.objects.create_user("tec_g", password=SENHA, loja=self.lojas["gratis"], cargo="tecnico",
                                          funcoes=["os.criar", "os.editar"])
        for o in self.encher("gratis", 10):
            o.tecnico = self.admins["gratis"]
            o.save(update_fields=["tecnico"])
        self.client.force_authenticate(user=tec)
        self.assert_limite(self.criar("gratis"), 10)

    def test_no_limite_tudo_menos_criar_continua_funcionando(self):
        os_ = self.encher("gratis", 10)[0]
        ItemOS.objects.create(os=os_, tipo="servico", descricao="Conserto", quantidade=1, valor_unitario=80)
        outra = OrdemServico.objects.filter(loja=self.lojas["gratis"]).exclude(pk=os_.pk).first()
        self.entrar("gratis")
        self.assert_limite(self.criar("gratis"), 10)

        self.assertEqual(self.client.get(f"/api/os/{os_.id}/").status_code, 200)
        self.assertEqual(self.client.get("/api/os/").status_code, 200)
        self.assertEqual(self.client.patch(f"/api/os/{os_.id}/", {"laudo": "Tela trocada"}, format="json").status_code, 200)
        r = self.client.post(f"/api/os/{os_.id}/status/", {"status": "finalizado"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        r = self.client.post(f"/api/os/{os_.id}/pagar/", {"forma": "pix"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["status"], "pago")
        self.assert_plano(self.client.get(f"/api/os/{os_.id}/pdf/"))  # PDF não é do grátis (com ou sem limite)
        self.assertEqual(self.client.get(f"/api/os/{os_.id}/whatsapp/").status_code, 200)
        r = self.client.post("/api/itens/", {"os": outra.id, "tipo": "servico", "descricao": "Limpeza",
                                             "valor_unitario": "20.00"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.client.delete(f"/api/os/{outra.id}/").status_code, 204)

    def test_bloqueio_nao_cria_nada(self):
        self.encher("gratis", 10)
        self.entrar("gratis")
        clientes_antes = Cliente.objects.filter(loja=self.lojas["gratis"]).count()
        self.assert_limite(self.criar("gratis"), 10)
        self.assertEqual(OrdemServico.objects.filter(loja=self.lojas["gratis"]).count(), 10)
        self.assertEqual(Cliente.objects.filter(loja=self.lojas["gratis"]).count(), clientes_antes)

    def test_contagem_acontece_dentro_da_trava_da_loja(self):
        """Estrutural (vale em qualquer banco): a contagem roda na transação, depois de ler (travar) a loja."""
        original = planos.os_criadas_no_mes
        chamadas = []

        def espiao(loja, *a, **kw):
            chamadas.append({"atomico": connection.in_atomic_block,
                             "loja_lida": any('"core_loja"' in q["sql"] for q in ctx.captured_queries)})
            return original(loja, *a, **kw)

        self.entrar("gratis")
        with CaptureQueriesContext(connection) as ctx, mock.patch("core.views.planos.os_criadas_no_mes", side_effect=espiao):
            self.assertEqual(self.criar("gratis").status_code, 201)
        self.assertEqual(chamadas, [{"atomico": True, "loja_lida": True}])


@unittest.skipUnless(connection.vendor == "postgresql", "concorrência real só no PostgreSQL (o SQLite ignora select_for_update)")
class LimiteOSConcorrenciaTest(TransactionTestCase):
    def test_duas_criacoes_simultaneas_nao_passam_do_limite(self):
        loja = Loja.objects.create(nome="Concorrência", plano="gratis")
        admin = Usuario.objects.create_user("admin_conc", password=SENHA, loja=loja, cargo="admin")
        cliente = Cliente.objects.create(loja=loja, nome="Cliente")
        for _ in range(9):  # falta 1 vaga
            OrdemServico.objects.create(loja=loja, cliente=cliente, defeito="x")
        largada = threading.Barrier(2)
        resultados = []

        def criar():
            try:
                c = APIClient()
                c.force_authenticate(user=admin)
                largada.wait()
                resultados.append(c.post("/api/os/", {"cliente": cliente.id, "defeito": "x", "categoria": "celular"},
                                         format="json").status_code)
            finally:
                connection.close()

        threads = [threading.Thread(target=criar) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sorted(resultados), [201, 403])
        self.assertEqual(OrdemServico.objects.filter(loja=loja).count(), 10)
