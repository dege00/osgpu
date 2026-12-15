"""Contador mensal de OS (UsoMensalOS): só aumenta, então apagar/pagar/cancelar não libera vaga do plano."""
from datetime import datetime, timedelta
from unittest import mock

from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from django.utils import timezone

from . import planos
from .models import Cliente, HistoricoStatus, ItemOS, Loja, OrdemServico, UsoMensalOS, Usuario
from .test_planos_limite_os import inicio_do_mes
from .test_planos_travas import BasePlano
from .tests import COMO_ANTES_DOS_PLANOS


def relogio(quando):
    return mock.patch("django.utils.timezone.now", return_value=quando)


class ContadorOSTest(BasePlano):
    def criar(self, plano="gratis", **extra):
        dados = {"cliente": Cliente.objects.get(loja=self.lojas[plano]).id, "defeito": "Não liga", "categoria": "celular"}
        return self.client.post("/api/os/", {**dados, **extra}, format="json")

    def criar_n(self, n, plano="gratis"):
        ids = []
        for _ in range(n):
            r = self.criar(plano)
            self.assertEqual(r.status_code, 201, r.data)
            ids.append(r.data["id"])
        return ids

    def sem_contador(self, n, plano="gratis"):
        """n OS no mês e nenhum contador: como fica uma loja logo depois do deploy."""
        ids = self.criar_n(n, plano)
        UsoMensalOS.objects.all().delete()
        return ids

    def contador(self, plano="gratis"):
        return UsoMensalOS.objects.get(loja=self.lojas[plano]).criadas

    def uso(self):
        return self.client.get("/api/auth/eu/").data["loja"]["uso_os"]

    def assert_bloqueada(self):
        r = self.criar()
        self.assertEqual(r.status_code, 403, r.data)
        self.assertEqual(r.data["code"], "limite_os")
        self.assertEqual(r.data["detail"],
                         "Limite de 10 OS do mês atingido. Para criar mais, mude para um plano superior.")
        self.assertEqual(self.uso(), {"usadas": 10, "limite": 10, "restantes": 0})

    def test_apagar_nao_libera_vaga(self):
        self.entrar("gratis")
        ids = self.criar_n(10)
        self.assert_bloqueada()
        self.assertEqual(self.client.delete(f"/api/os/{ids[0]}/").status_code, 204)
        self.assert_bloqueada()
        for i in ids[1:]:
            self.assertEqual(self.client.delete(f"/api/os/{i}/").status_code, 204)
        self.assertEqual(OrdemServico.objects.filter(loja=self.lojas["gratis"]).count(), 0)
        self.assert_bloqueada()

    def test_pagar_cancelar_e_reabrir_nao_liberam(self):
        self.entrar("gratis")
        ids = self.criar_n(10)
        ItemOS.objects.create(os_id=ids[0], tipo="servico", descricao="Conserto", quantidade=1, valor_unitario=80)
        r = self.client.post(f"/api/os/{ids[0]}/pagar/", {"forma": "pix"}, format="json")
        self.assertEqual((r.status_code, r.data["status"]), (200, "pago"))
        self.assert_bloqueada()
        for novo in ("cancelado", "em_analise"):
            with self.subTest(status=novo):
                r = self.client.post(f"/api/os/{ids[1]}/status/", {"status": novo}, format="json")
                self.assertEqual((r.status_code, r.data["status"]), (200, novo))
                self.assert_bloqueada()

    def test_mes_seguinte_comeca_do_zero(self):
        self.entrar("gratis")
        with relogio(inicio_do_mes() - timedelta(seconds=1)):
            self.criar_n(10)
            self.assertEqual(self.criar().status_code, 403)
        self.assertEqual(self.uso(), {"usadas": 0, "limite": 10, "restantes": 10})
        self.criar_n(1)
        self.assertEqual(self.uso()["usadas"], 1)
        self.assertEqual(sorted(UsoMensalOS.objects.filter(loja=self.lojas["gratis"]).values_list("criadas", flat=True)),
                         [1, 10])

    def test_mes_e_o_do_fuso_da_loja(self):
        # 01/04 02:59 em UTC ainda é 31/03 23:59 em Fortaleza.
        virada = timezone.make_aware(datetime(2025, 4, 1))
        loja = self.lojas["gratis"]
        for quando in (virada - timedelta(minutes=1), virada):
            with relogio(quando.astimezone(timezone.get_fixed_timezone(0))):
                OrdemServico.objects.create(loja=loja, cliente=Cliente.objects.get(loja=loja), defeito="x")
        self.assertEqual(list(UsoMensalOS.objects.filter(loja=loja).order_by("ano", "mes")
                              .values_list("ano", "mes", "criadas")), [(2025, 3, 1), (2025, 4, 1)])

    def test_comeca_pela_quantidade_existente(self):
        self.entrar("gratis")
        self.sem_contador(7)
        self.assertEqual(self.uso(), {"usadas": 7, "limite": 10, "restantes": 3})
        self.assertFalse(UsoMensalOS.objects.exists())  # consultar não grava
        self.criar_n(1)
        self.assertEqual(self.contador(), 8)
        self.criar_n(2)
        self.assert_bloqueada()

    def test_apagar_antes_de_existir_contador_nao_libera(self):
        self.entrar("gratis")
        ids = self.sem_contador(10)
        self.assertEqual(self.client.delete(f"/api/os/{ids[0]}/").status_code, 204)
        self.assertEqual(self.contador(), 10)
        self.assert_bloqueada()

    def test_planos_sem_limite(self):
        Loja.objects.filter(pk=self.lojas["gratis"].pk).update(limite_os_mes=0)
        for plano in ("gratis", "basico", "completo"):
            with self.subTest(plano=plano):
                self.entrar(plano)
                self.criar_n(12, plano)
                self.assertEqual(self.uso(), {"usadas": 12, "limite": None, "restantes": None})

    def test_loja_como_antes_dos_planos(self):
        loja = Loja.objects.create(nome="Loja Antiga", **COMO_ANTES_DOS_PLANOS)
        cliente = Cliente.objects.create(loja=loja, nome="C")
        self.client.force_authenticate(user=Usuario.objects.create_user("adm_ant", loja=loja, cargo="admin"))
        for n in range(1, 13):
            r = self.client.post("/api/os/", {"cliente": cliente.id, "defeito": "x", "categoria": "celular"}, format="json")
            self.assertEqual((r.status_code, r.data["numero"]), (201, n))
        self.assertEqual(self.client.delete(f"/api/os/{r.data['id']}/").status_code, 204)
        self.assertIsNone(self.uso()["restantes"])

    def test_erro_de_validacao_nao_consome_vaga(self):
        self.entrar("gratis")
        self.criar_n(1)
        self.assertEqual(self.criar(defeito="").status_code, 400)
        self.assertEqual(self.contador(), 1)

    def test_falha_ao_gravar_desfaz_o_incremento(self):
        loja = self.lojas["gratis"]
        cliente = Cliente.objects.get(loja=loja)
        OrdemServico.objects.create(loja=loja, cliente=cliente, defeito="x")
        with mock.patch.object(HistoricoStatus.objects, "create", side_effect=RuntimeError("falhou")):
            with self.assertRaises(RuntimeError):
                OrdemServico.objects.create(loja=loja, cliente=cliente, defeito="x")
        self.assertEqual(OrdemServico.objects.filter(loja=loja).count(), 1)
        self.assertEqual(self.contador(), 1)

    def test_bloqueio_nao_incrementa_e_editar_tambem_nao(self):
        self.entrar("gratis")
        ids = self.criar_n(10)
        self.assert_bloqueada()
        self.client.patch(f"/api/os/{ids[0]}/", {"laudo": "ok"}, format="json")
        self.assertEqual(self.contador(), 10)

    def test_numero_informado_tambem_conta(self):
        loja = self.lojas["gratis"]
        OrdemServico.objects.create(loja=loja, cliente=Cliente.objects.get(loja=loja), defeito="x", numero=50)
        self.assertEqual(self.contador(), 1)

    def test_unico_por_loja_e_mes_e_lojas_separadas(self):
        self.entrar("gratis")
        self.criar_n(2)
        self.entrar("basico")
        self.criar_n(1, "basico")
        self.assertEqual((self.contador("gratis"), self.contador("basico")), (2, 1))
        uso = UsoMensalOS.objects.get(loja=self.lojas["gratis"])
        with self.assertRaises(IntegrityError), transaction.atomic():
            UsoMensalOS.objects.create(loja=uso.loja, ano=uso.ano, mes=uso.mes)

    def test_apagar_a_loja_leva_o_contador(self):
        loja = Loja.objects.create(nome="Some", plano="gratis")
        planos.iniciar_contador_os(loja.pk)
        loja.delete()
        self.assertFalse(UsoMensalOS.objects.exists())


class MigracaoContadorTest(TransactionTestCase):
    """A 0017 só cria a tabela: dados existentes ficam iguais e nenhum contador é gravado."""

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_aditiva(self):
        executor = MigrationExecutor(connection)
        executor.migrate([("core", "0016_loja_termo_garantia_vazio")])
        antigo = executor.loader.project_state([("core", "0016_loja_termo_garantia_vazio")]).apps
        loja = antigo.get_model("core", "Loja").objects.create(nome="Antiga", plano="completo", limite_os_mes=0,
                                                              limite_usuarios=0)
        cliente = antigo.get_model("core", "Cliente").objects.create(loja=loja, nome="C")
        for n in (1, 2, 3):
            antigo.get_model("core", "OrdemServico").objects.create(loja=loja, cliente=cliente, numero=n, defeito="x")
        tabelas = ("core_loja", "core_cliente", "core_ordemservico")

        def linhas():
            with connection.cursor() as c:
                return [c.execute(f"SELECT * FROM {t} ORDER BY id") and None or c.fetchall() for t in tabelas]

        antes = linhas()
        executor = MigrationExecutor(connection)
        executor.migrate([("core", "0017_usomensalos")])
        self.assertEqual(linhas(), antes)
        self.assertEqual(UsoMensalOS.objects.count(), 0)
        self.assertEqual(planos.uso_os(Loja.objects.get(pk=loja.pk)), {"usadas": 3, "limite": None, "restantes": None})
