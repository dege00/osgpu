"""Prova que as migrations do white-label são aditivas: dados antigos continuam iguais e o login segue funcionando."""
from django.contrib.auth.hashers import make_password
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from .models import (Cliente, Loja, OrdemServico, TemaLoja, Usuario)


class MigracaoWhiteLabelTest(TransactionTestCase):
    migrate_from = [("core", "0012_usuario_tentativas_login")]
    migrate_to = [("core", "0014_temaloja")]

    def setUp(self):
        self.executor = MigrationExecutor(connection)
        self.executor.migrate(self.migrate_from)
        antigo = self.executor.loader.project_state(self.migrate_from).apps
        LojaA = antigo.get_model("core", "Loja")
        UsuarioA = antigo.get_model("core", "Usuario")
        ClienteA = antigo.get_model("core", "Cliente")
        OSA = antigo.get_model("core", "OrdemServico")

        loja = LojaA.objects.create(nome="Loja Antiga")
        UsuarioA.objects.create(
            username="ana", password=make_password("SenhaForte123"), loja=loja, cargo="admin",
        )
        cliente = ClienteA.objects.create(loja=loja, nome="Cliente Antigo", telefone="86999990000")
        self.os = OSA.objects.create(
            loja=loja, cliente=cliente, numero=1, tipo_aparelho="Celular", imei="12345678901234567",
            defeito="Tela", checklist={"Liga": True},
        )
        self.loja_id = loja.pk

        self.antes = {
            "Loja": LojaA.objects.count(),
            "Usuario": UsuarioA.objects.count(),
            "Cliente": ClienteA.objects.count(),
            "OrdemServico": OSA.objects.count(),
        }

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_migra_sem_perder_dados_e_login_continua(self):
        self.executor = MigrationExecutor(connection)
        self.executor.loader.build_graph()
        self.executor.migrate(self.migrate_to)
        # Os modelos abaixo são os atuais: segue até a última migration (as posteriores também são aditivas).
        self.executor.loader.build_graph()
        self.executor.migrate(self.executor.loader.graph.leaf_nodes())

        depois = {
            "Loja": Loja.objects.count(),
            "Usuario": Usuario.objects.count(),
            "Cliente": Cliente.objects.count(),
            "OrdemServico": OrdemServico.objects.count(),
        }
        print(f"\n[white-label] contagens antes: {self.antes}")
        print(f"[white-label] contagens depois: {depois}")
        self.assertEqual(self.antes, depois)

        loja = Loja.objects.get(pk=self.loja_id)
        self.assertIsNone(loja.slug)
        os_migrada = OrdemServico.objects.get(pk=self.os.pk)
        self.assertEqual(os_migrada.defeito, "Tela")

        self.assertTrue(self.client.login(username="ana", password="SenhaForte123"))

        TemaLoja.objects.create(loja=loja, cor_menu="#112233", cor_destaque="#445566")
        self.assertEqual(TemaLoja.objects.count(), 1)
        self.assertEqual(Loja.objects.first().tema.cor_menu, "#112233")
