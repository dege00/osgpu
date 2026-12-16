from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from rest_framework.test import APITestCase

from .funcoes import FUNCOES, MODELOS, TODAS, validar_funcoes
from .models import Loja, Usuario
from .tests import COMO_ANTES_DOS_PLANOS


class CatalogoTest(APITestCase):
    def test_modelos_usam_so_funcoes_do_catalogo(self):
        for nome, lista in MODELOS.items():
            with self.subTest(modelo=nome):
                self.assertEqual(set(lista) - set(FUNCOES), set())

    def test_validar_limpa_repeticao_e_ordena(self):
        self.assertEqual(validar_funcoes(["os.editar", "os.criar", "os.editar"]), ["os.criar", "os.editar"])

    def test_validar_recusa_desconhecida_e_formato_errado(self):
        with self.assertRaises(ValueError):
            validar_funcoes(["os.criar", "apagar.tudo"])
        with self.assertRaises(ValueError):
            validar_funcoes("os.criar")
        with self.assertRaises(ValueError):
            validar_funcoes([1])


class UsuarioFuncoesTest(APITestCase):
    def setUp(self):
        self.loja = Loja.objects.create(nome="Loja A", **COMO_ANTES_DOS_PLANOS)
        self.admin = Usuario.objects.create_user("admin", password="SenhaForte123", loja=self.loja, cargo="admin")
        self.client.force_authenticate(user=self.admin)

    def test_admin_tem_todas_as_funcoes(self):
        self.assertTrue(self.admin.pode("financeiro.ver"))
        self.assertEqual(self.admin.funcoes_efetivas, TODAS)
        r = self.client.get("/api/auth/eu/")
        self.assertEqual(r.data["permissoes"], TODAS)

    def test_cria_usuario_com_caixinhas(self):
        r = self.client.post("/api/usuarios/", {
            "username": "joao", "first_name": "João", "senha": "SenhaForte123", "cargo": "tecnico",
            "funcoes": ["os.editar", "os.criar"],
        }, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        u = Usuario.objects.get(username="joao")
        self.assertEqual(u.funcoes, ["os.criar", "os.editar"])
        self.assertTrue(u.pode("os.criar"))
        self.assertFalse(u.pode("financeiro.ver"))
        self.assertEqual(r.data["permissoes"], ["os.criar", "os.editar"])

    def test_funcao_desconhecida_retorna_400(self):
        r = self.client.post("/api/usuarios/", {
            "username": "x", "first_name": "X", "senha": "SenhaForte123", "funcoes": ["root"],
        }, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("funcoes", r.data)

    def test_edita_funcoes(self):
        u = Usuario.objects.create_user("ana", password="SenhaForte123", loja=self.loja, cargo="atendente",
                                        funcoes=["os.criar"])
        r = self.client.patch(f"/api/usuarios/{u.id}/", {"funcoes": ["financeiro.ver"]}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        u.refresh_from_db()
        self.assertEqual(u.funcoes, ["financeiro.ver"])

    def test_catalogo_so_para_admin(self):
        r = self.client.get("/api/funcoes/")
        self.assertEqual(r.status_code, 200)
        chaves = [f["chave"] for g in r.data["grupos"] for f in g["funcoes"]]
        self.assertEqual(chaves, TODAS)
        self.assertIn("tecnico", r.data["modelos"])
        comum = Usuario.objects.create_user("comum", password="SenhaForte123", loja=self.loja, cargo="atendente",
                                            funcoes=TODAS)
        self.client.force_authenticate(user=comum)
        self.assertEqual(self.client.get("/api/funcoes/").status_code, 403)


# Funções que existiam na migration 0010 (as criadas depois não entram nos usuários antigos).
TODAS_NA_0010 = [f for f in TODAS if f != "vitrine.editar"]


class MigracaoFuncoesTest(TransactionTestCase):
    """Usuários que já existem mantêm o acesso que tinham antes das funções."""
    antes = [("core", "0009_servico_itemos_servico")]
    depois = [("core", "0010_usuario_funcoes")]

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.antes)
        apps = executor.loader.project_state(self.antes).apps
        LojaA = apps.get_model("core", "Loja")
        UsuarioA = apps.get_model("core", "Usuario")
        loja = LojaA.objects.create(nome="Loja antiga")
        for nome, cargo in (("adm", "admin"), ("ate", "atendente"), ("tec", "tecnico")):
            UsuarioA.objects.create(username=nome, loja=loja, cargo=cargo)

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_preserva_acessos(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(self.depois)
        apps = executor.loader.project_state(self.depois).apps
        UsuarioD = apps.get_model("core", "Usuario")
        self.assertEqual(UsuarioD.objects.get(username="adm").funcoes, [])
        self.assertEqual(UsuarioD.objects.get(username="ate").funcoes, TODAS_NA_0010)
        tec = UsuarioD.objects.get(username="tec").funcoes
        self.assertNotIn("os.ver_todas", tec)
        self.assertEqual(set(tec), set(TODAS_NA_0010) - {"os.ver_todas"})
