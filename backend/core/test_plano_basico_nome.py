"""Plano básico: o administrador altera o termo de garantia e o nome da loja (este uma única vez)."""
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from rest_framework.test import APITestCase

from .models import Loja, Usuario
from .test_planos_travas import SENHA, BasePlano
from .tests import COMO_ANTES_DOS_PLANOS


class BasicoNomeETermoTest(BasePlano):
    def patch(self, dados, plano="basico"):
        self.entrar(plano)
        return self.client.patch("/api/auth/eu/", dados, format="json")

    def loja(self, plano="basico"):
        loja = self.lojas[plano]
        loja.refresh_from_db()
        return loja

    def test_termo_de_garantia_quantas_vezes_quiser(self):
        for termo in ("Garantia de 90 dias.", "Garantia de 30 dias.", ""):
            with self.subTest(termo=termo):
                r = self.patch({"termo_garantia": termo})
                self.assertEqual(r.status_code, 200, r.data)
                self.assertEqual(self.loja().termo_garantia, termo)
        self.assertFalse(self.loja().nome_alterado)

    def test_nome_so_uma_vez(self):
        r = self.patch({"nome": "Assistência Nova"})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["loja"]["nome"], "Assistência Nova")
        self.assertTrue(r.data["loja"]["nome_alterado"])
        self.assertEqual((self.loja().nome, self.loja().nome_alterado), ("Assistência Nova", True))

        r = self.patch({"nome": "Outro Nome", "termo_garantia": "Novo termo"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.data["code"], "nome_ja_alterado")
        self.assertEqual(r.data["detail"], "O nome da loja já foi alterado uma vez. Para mudar de novo, fale com o suporte.")
        loja = self.loja()
        self.assertEqual((loja.nome, loja.termo_garantia), ("Assistência Nova", ""))  # nada da requisição foi gravado

    def test_mesmo_nome_nao_gasta_a_troca(self):
        r = self.patch({"nome": "  Loja basico  ", "termo_garantia": "Termo"})  # espaços são ignorados
        self.assertEqual(r.status_code, 200, r.data)
        self.assertFalse(self.loja().nome_alterado)
        self.assertEqual(self.patch({"nome": "Nome Novo"}).status_code, 200)

    def test_depois_da_troca_termo_e_mesmo_nome_continuam(self):
        self.patch({"nome": "Assistência Nova"})
        r = self.patch({"nome": "Assistência Nova", "termo_garantia": "Garantia de 60 dias."})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.loja().termo_garantia, "Garantia de 60 dias.")

    def test_campos_da_administracao_continuam_bloqueados(self):
        antes = self.loja().nome
        for campo, valor in (("telefone", "86911112222"), ("documento", "123"), ("endereco", "Rua B")):
            with self.subTest(campo=campo):
                r = self.patch({"nome": "Tentativa", campo: valor})
                self.assertEqual(r.status_code, 403)
                self.assertEqual(r.data["code"], "plano")
        loja = self.loja()
        self.assertEqual((loja.nome, loja.telefone, loja.documento, loja.endereco, loja.nome_alterado),
                         (antes, "", "", "", False))

    def test_plano_e_limites_continuam_so_leitura(self):
        r = self.patch({"termo_garantia": "x", "plano": "completo", "limite_usuarios": 0, "nome_alterado": False})
        self.assertEqual(r.status_code, 200, r.data)
        loja = self.loja()
        self.assertEqual((loja.plano, loja.limite_usuarios), ("basico", None))

    def test_flag_nao_e_editavel_pelo_lojista(self):
        self.patch({"nome": "Assistência Nova"})
        self.patch({"nome_alterado": False})
        self.assertTrue(self.loja().nome_alterado)

    def test_so_o_administrador(self):
        tec = Usuario.objects.create_user("tec_b", password=SENHA, loja=self.lojas["basico"], cargo="tecnico",
                                          funcoes=["loja.configurar"])
        self.client.force_authenticate(user=tec)
        r = self.client.patch("/api/auth/eu/", {"termo_garantia": "x"}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertNotIn("code", r.data)

    def test_gratis_continua_sem_alterar_nada(self):
        for dados in ({"nome": "Novo"}, {"termo_garantia": "x"}):
            with self.subTest(dados=dados):
                r = self.patch(dados, plano="gratis")
                self.assertEqual(r.status_code, 403)
                self.assertEqual(r.data["code"], "plano")
        loja = self.loja("gratis")
        self.assertEqual((loja.nome, loja.termo_garantia, loja.nome_alterado), ("Loja gratis", "", False))

    def test_completo_sem_limite_de_troca(self):
        for nome in ("Nome 1", "Nome 2", "Nome 3"):
            r = self.patch({"nome": nome, "telefone": "86933334444"}, plano="completo")
            self.assertEqual(r.status_code, 200, r.data)
        loja = self.loja("completo")
        self.assertEqual((loja.nome, loja.telefone, loja.nome_alterado), ("Nome 3", "86933334444", False))


class ComoAntesDosPlanosNomeTest(APITestCase):
    def test_loja_do_arthur_troca_nome_e_dados_como_antes(self):
        loja = Loja.objects.create(nome="Antiga", **COMO_ANTES_DOS_PLANOS)
        admin = Usuario.objects.create_user("admin_a", password=SENHA, loja=loja, cargo="admin")
        self.client.force_authenticate(user=admin)
        for nome in ("Nova 1", "Nova 2"):
            r = self.client.patch("/api/auth/eu/", {"nome": nome, "endereco": "Rua A", "termo_garantia": "T"}, format="json")
            self.assertEqual(r.status_code, 200, r.data)
        loja.refresh_from_db()
        self.assertEqual((loja.nome, loja.endereco, loja.termo_garantia, loja.nome_alterado), ("Nova 2", "Rua A", "T", False))


class MigracaoNomeAlteradoTest(TransactionTestCase):
    migrate_from = [("core", "0016_loja_termo_garantia_vazio")]
    migrate_to = [("core", "0017_loja_nome_alterado")]

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        LojaA = executor.loader.project_state(self.migrate_from).apps.get_model("core", "Loja")
        self.ids = [LojaA.objects.create(nome=n, plano=p).pk for n, p in (("A", "completo"), ("B", "basico"))]

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_lojas_existentes_podem_trocar_o_nome_uma_vez(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(self.migrate_to)
        # Os modelos abaixo são os atuais: segue até a última migration (as posteriores também são aditivas).
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())
        self.assertEqual(list(Loja.objects.filter(pk__in=self.ids).values_list("nome", "nome_alterado").order_by("nome")),
                         [("A", False), ("B", False)])
