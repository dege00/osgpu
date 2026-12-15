"""Prova que a migration dos planos é aditiva: loja existente vira "completo" sem limites; loja nova nasce grátis."""
from django.contrib.auth.hashers import make_password
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from . import planos
from .models import Cliente, Loja, OrdemServico, Usuario


class MigracaoPlanosTest(TransactionTestCase):
    migrate_from = [("core", "0014_temaloja")]
    migrate_to = [("core", "0015_loja_plano")]

    def setUp(self):
        self.executor = MigrationExecutor(connection)
        self.executor.migrate(self.migrate_from)
        antigo = self.executor.loader.project_state(self.migrate_from).apps
        LojaA = antigo.get_model("core", "Loja")
        UsuarioA = antigo.get_model("core", "Usuario")
        ClienteA = antigo.get_model("core", "Cliente")
        OSA = antigo.get_model("core", "OrdemServico")

        loja = LojaA.objects.create(nome="Loja Antiga", slug="lojaantiga")
        for i in range(4):  # mais usuários que o limite do completo (3): nada pode ser cortado
            UsuarioA.objects.create(username=f"u{i}", password=make_password("SenhaForte123"), loja=loja, cargo="admin")
        cliente = ClienteA.objects.create(loja=loja, nome="Cliente Antigo", telefone="86999990000")
        for numero in range(1, 13):  # mais OS no mês que o limite do grátis (10)
            OSA.objects.create(loja=loja, cliente=cliente, numero=numero, tipo_aparelho="Celular", defeito="Tela")
        self.loja_id = loja.pk
        self.antes = {"Loja": LojaA.objects.count(), "Usuario": UsuarioA.objects.count(),
                      "Cliente": ClienteA.objects.count(), "OrdemServico": OSA.objects.count()}

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_loja_existente_vira_completo_sem_limites_e_nova_nasce_gratis(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(self.migrate_to)

        depois = {"Loja": Loja.objects.count(), "Usuario": Usuario.objects.count(),
                  "Cliente": Cliente.objects.count(), "OrdemServico": OrdemServico.objects.count()}
        self.assertEqual(self.antes, depois)

        loja = Loja.objects.get(pk=self.loja_id)
        self.assertEqual(loja.plano, "completo")
        self.assertEqual(loja.slug, "lojaantiga")
        self.assertEqual((loja.limite_os_mes, loja.limite_usuarios), (0, 0))
        self.assertIsNone(planos.limite_os_mes(loja))
        self.assertIsNone(planos.limite_usuarios(loja))
        self.assertEqual(planos.recursos_do_plano(loja), planos.TODOS)
        nova = Loja.objects.create(nome="Loja Nova")
        nova.refresh_from_db()
        self.assertEqual(nova.plano, "gratis")
        self.assertIsNone(nova.limite_os_mes)
        self.assertIsNone(nova.limite_usuarios)
        self.assertEqual(planos.limite_os_mes(nova), 10)

        # O uso do mês lê o contador (0017): segue até a última migration para conferir.
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())
        self.assertEqual(planos.uso_os(loja), {"usadas": 12, "limite": None, "restantes": None})
