"""Etapa 2 dos planos: o plano vale no servidor (recursos travados, permissões filtradas, limite de usuários)."""
from unittest import mock

from rest_framework.test import APITestCase

from . import planos
from .funcoes import TODAS
from .models import Cliente, ItemOS, Lancamento, Loja, OrdemServico, Peca, Usuario
from .serializers import LojaSerializer
from .tests import COMO_ANTES_DOS_PLANOS

SENHA = "SenhaForte123"


class BasePlano(APITestCase):
    """Uma loja por plano, cada uma com um admin; loja grátis/básico sem exceção (como loja nova)."""

    def setUp(self):
        self.lojas = {p: Loja.objects.create(nome=f"Loja {p}", plano=p) for p in ("gratis", "basico", "completo")}
        self.admins = {p: Usuario.objects.create_user(f"admin_{p}", password=SENHA, loja=loja, cargo="admin")
                       for p, loja in self.lojas.items()}
        for loja in self.lojas.values():
            Peca.objects.create(loja=loja, nome="Tela", sku="T1", custo=30, preco=100, quantidade=10, minimo=20)
            Cliente.objects.create(loja=loja, nome="Cliente", telefone="86999990000")

    def entrar(self, plano):
        # Relido do banco, como acontece em cada requisição real.
        self.client.force_authenticate(user=Usuario.objects.get(pk=self.admins[plano].pk))

    def assert_plano(self, r):
        self.assertEqual(r.status_code, 403, getattr(r, "data", r))
        self.assertEqual(r.data["code"], "plano")
        self.assertEqual(r.data["detail"], "Recurso disponível em um plano superior.")


ROTAS = {
    "financeiro": [("get", "/api/lancamentos/", None), ("get", "/api/lancamentos/resumo/", None),
                   ("post", "/api/lancamentos/", {"tipo": "saida", "descricao": "Aluguel", "valor": "10.00"})],
    "estoque": [("get", "/api/pecas/", None), ("get", "/api/pecas/por_codigo/?codigo=T1", None),
                ("post", "/api/pecas/", {"nome": "Bateria", "preco": "50.00"})],
    "exportar": [("get", "/api/exportar/clientes/", None), ("get", "/api/exportar/pecas/", None)],
}


class RecursosTravadosTest(BasePlano):
    def _chamar(self, metodo, url, dados):
        return getattr(self.client, metodo)(url, dados, format="json") if dados else getattr(self.client, metodo)(url)

    def test_gratis_recebe_403_plano_em_cada_recurso_travado(self):
        self.entrar("gratis")
        for recurso, rotas in ROTAS.items():
            for metodo, url, dados in rotas:
                with self.subTest(recurso=recurso, url=url, metodo=metodo):
                    self.assert_plano(self._chamar(metodo, url, dados))
        self.assertEqual(Lancamento.objects.filter(loja=self.lojas["gratis"]).count(), 0)
        self.assertEqual(Peca.objects.filter(loja=self.lojas["gratis"]).count(), 1)

    def test_completo_usa_todos_os_recursos(self):
        self.entrar("completo")
        for recurso, rotas in ROTAS.items():
            for metodo, url, dados in rotas:
                with self.subTest(recurso=recurso, url=url, metodo=metodo):
                    self.assertIn(self._chamar(metodo, url, dados).status_code, (200, 201))

    def test_basico_tem_financeiro_e_estoque_mas_nao_exportar(self):
        self.entrar("basico")
        for recurso in ("financeiro", "estoque"):
            for metodo, url, dados in ROTAS[recurso]:
                with self.subTest(url=url, metodo=metodo):
                    self.assertIn(self._chamar(metodo, url, dados).status_code, (200, 201))
        for metodo, url, dados in ROTAS["exportar"]:
            with self.subTest(url=url):
                self.assert_plano(self._chamar(metodo, url, dados))

    def test_rotas_livres_continuam_no_gratis(self):
        self.entrar("gratis")
        for url in ("/api/os/", "/api/clientes/", "/api/servicos/", "/api/dashboard/", "/api/auth/eu/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_sem_login_continua_401(self):
        self.assertEqual(self.client.get("/api/lancamentos/").status_code, 401)

    def test_funcao_sem_plano_e_plano_sem_funcao(self):
        # Plano tem o recurso, mas o usuário não tem a função: continua o 403 da função (sem code=plano).
        tec = Usuario.objects.create_user("tec_c", password=SENHA, loja=self.lojas["completo"], cargo="tecnico")
        self.client.force_authenticate(user=tec)
        r = self.client.get("/api/lancamentos/")
        self.assertEqual(r.status_code, 403)
        self.assertNotIn("code", r.data)


class DashboardTest(BasePlano):
    def test_gratis_omite_valores_e_estoque_sem_erro(self):
        self.entrar("gratis")
        r = self.client.get("/api/dashboard/")
        self.assertEqual(r.status_code, 200)
        for campo in ("estoque_baixo", "entradas_mes", "saidas_mes", "saldo_mes", "a_receber"):
            self.assertNotIn(campo, r.data)
        self.assertIn("por_status", r.data)
        self.assertIn("abertas", r.data)

    def test_basico_e_completo_trazem_tudo(self):
        for plano in ("basico", "completo"):
            with self.subTest(plano=plano):
                self.entrar(plano)
                r = self.client.get("/api/dashboard/")
                self.assertEqual(r.data["estoque_baixo"], 1)
                for campo in ("entradas_mes", "saidas_mes", "saldo_mes", "a_receber"):
                    self.assertIn(campo, r.data)


class PermissoesFiltradasTest(BasePlano):
    DEPENDENTES = {"financeiro.ver", "financeiro.lancar", "dados.exportar", "estoque.editar", "loja.configurar",
                   "vitrine.editar"}

    def permissoes(self, plano):
        self.entrar(plano)
        return self.client.get("/api/auth/eu/").data["permissoes"]

    def test_admin_por_plano(self):
        self.assertEqual(self.permissoes("completo"), TODAS)
        self.assertEqual(self.permissoes("gratis"), [f for f in TODAS if f not in self.DEPENDENTES])
        self.assertEqual(self.permissoes("basico"), [f for f in TODAS if f not in ("dados.exportar", "loja.configurar")])

    def test_gratis_mantem_os_receber_e_custos(self):
        perms = self.permissoes("gratis")
        self.assertIn("os.receber", perms)
        self.assertIn("custos.ver", perms)
        self.assertNotIn("loja.configurar", perms)   # ajustes da loja: só com o recurso administracao
        self.assertNotIn("loja.configurar", self.permissoes("basico"))
        self.assertIn("loja.configurar", self.permissoes("completo"))

    def test_funcao_marcada_nao_vale_fora_do_plano(self):
        u = Usuario.objects.create_user("atend_g", password=SENHA, loja=self.lojas["gratis"], cargo="atendente",
                                        funcoes=["financeiro.ver", "os.criar", "dados.exportar"])
        self.assertFalse(u.pode("financeiro.ver"))
        self.assertFalse(u.pode("dados.exportar"))
        self.assertTrue(u.pode("os.criar"))
        self.assertEqual(u.funcoes_efetivas, ["os.criar"])
        self.assertEqual(u.funcoes, ["financeiro.ver", "os.criar", "dados.exportar"])  # o que foi marcado fica guardado

    def test_mapa_de_funcoes_aponta_para_recursos_e_funcoes_validas(self):
        self.assertEqual(set(planos.RECURSO_DA_FUNCAO), self.DEPENDENTES)
        self.assertLessEqual(set(planos.RECURSO_DA_FUNCAO.values()), set(planos.TODOS))
        self.assertNotIn("os.receber", planos.RECURSO_DA_FUNCAO)


class ItemPecaTest(BasePlano):
    def _os(self, plano):
        loja = self.lojas[plano]
        return OrdemServico.objects.create(loja=loja, cliente=Cliente.objects.get(loja=loja), defeito="Tela")

    def test_gratis_nao_lanca_peca_do_estoque(self):
        os_ = self._os("gratis")
        peca = Peca.objects.get(loja=self.lojas["gratis"])
        self.entrar("gratis")
        r = self.client.post("/api/itens/", {"os": os_.id, "tipo": "peca", "peca": peca.id, "quantidade": 1}, format="json")
        self.assert_plano(r)
        peca.refresh_from_db()
        self.assertEqual(peca.quantidade, 10)
        self.assertFalse(ItemOS.objects.filter(os=os_).exists())

    def test_gratis_lanca_servico_avulso(self):
        os_ = self._os("gratis")
        self.entrar("gratis")
        r = self.client.post("/api/itens/", {"os": os_.id, "tipo": "servico", "descricao": "Troca de tela",
                                             "valor_unitario": "150.00"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)

    def test_completo_lanca_peca_e_baixa_estoque(self):
        os_ = self._os("completo")
        peca = Peca.objects.get(loja=self.lojas["completo"])
        self.entrar("completo")
        r = self.client.post("/api/itens/", {"os": os_.id, "tipo": "peca", "peca": peca.id, "quantidade": 2}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        peca.refresh_from_db()
        self.assertEqual(peca.quantidade, 8)


class ReceberNoGratisTest(BasePlano):
    def test_os_receber_funciona_no_gratis(self):
        loja = self.lojas["gratis"]
        os_ = OrdemServico.objects.create(loja=loja, cliente=Cliente.objects.get(loja=loja), defeito="Tela")
        ItemOS.objects.create(os=os_, tipo="servico", descricao="Conserto", quantidade=1, valor_unitario=80)
        self.entrar("gratis")
        r = self.client.post(f"/api/os/{os_.id}/pagar/", {"forma": "pix"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["status"], "pago")
        self.assertEqual(Lancamento.objects.filter(loja=loja, os=os_).count(), 1)


class LimiteUsuariosTest(BasePlano):
    def criar(self, username):
        return self.client.post("/api/usuarios/", {"username": username, "first_name": "X", "senha": SENHA,
                                                   "cargo": "tecnico"}, format="json")

    def assert_limite(self, r):
        self.assertEqual(r.status_code, 403, r.data)
        self.assertEqual(r.data["code"], "limite_usuarios")

    def test_gratis_so_o_admin(self):
        # O grátis não tem a tela de usuários (recurso administracao): nem lista nem cria.
        self.entrar("gratis")
        self.assert_plano(self.criar("novo"))
        self.assert_plano(self.client.get("/api/usuarios/"))
        self.assertEqual(Usuario.objects.filter(loja=self.lojas["gratis"]).count(), 1)

    def test_basico_nao_tem_a_tela_de_usuarios(self):
        self.entrar("basico")
        self.assert_plano(self.criar("novo"))
        self.assert_plano(self.client.get("/api/usuarios/"))
        self.assertEqual(Usuario.objects.filter(loja=self.lojas["basico"]).count(), 1)

    def test_no_limite_a_lista_continua(self):
        Loja.objects.filter(pk=self.lojas["completo"].pk).update(limite_usuarios=1)
        self.entrar("completo")
        self.assert_limite(self.criar("novo"))
        self.assertEqual(self.client.get("/api/usuarios/").status_code, 200)  # listar continua permitido

    def test_completo_ate_3(self):
        self.entrar("completo")
        self.assertEqual(self.criar("u2").status_code, 201)
        self.assertEqual(self.criar("u3").status_code, 201)
        self.assert_limite(self.criar("u4"))
        self.assertEqual(Usuario.objects.filter(loja=self.lojas["completo"]).count(), 3)

    def test_inativo_conta_na_vaga(self):
        for i in range(2):  # admin + 2 inativos = 3, o limite do completo
            Usuario.objects.create_user(f"inativo{i}", password=SENHA, loja=self.lojas["completo"], cargo="tecnico",
                                        is_active=False)
        self.entrar("completo")
        self.assert_limite(self.criar("novo"))

    def test_excecao_0_sem_limite_e_excecao_n(self):
        Loja.objects.filter(pk=self.lojas["completo"].pk).update(limite_usuarios=0)
        self.entrar("completo")
        for i in range(5):
            self.assertEqual(self.criar(f"livre{i}").status_code, 201)
        Loja.objects.filter(pk=self.lojas["completo"].pk).update(limite_usuarios=7)
        self.entrar("completo")
        self.assertEqual(self.criar("c2").status_code, 201)
        self.assert_limite(self.criar("c3"))

    def test_outra_loja_nao_conta(self):
        # Usuários de outras lojas não ocupam vaga.
        for i in range(5):
            Usuario.objects.create_user(f"outro{i}", password=SENHA, loja=self.lojas["gratis"], cargo="tecnico")
        self.entrar("completo")
        self.assertEqual(self.criar("c2").status_code, 201)


class PatchLojaNaoRegravaPlanoTest(BasePlano):
    def test_plano_trocado_durante_o_patch_nao_volta(self):
        loja = self.lojas["completo"]
        admin = Usuario.objects.select_related("loja").get(pk=self.admins["completo"].pk)  # loja lida como "completo"
        self.client.force_authenticate(user=admin)
        original = LojaSerializer.validate

        def trocar_plano_no_meio(serializer, attrs):
            # Outra pessoa (o dono do sistema) muda o plano e os limites enquanto o PATCH roda.
            Loja.objects.filter(pk=loja.pk).update(plano="basico", limite_os_mes=0, limite_usuarios=7)
            return original(serializer, attrs)

        with mock.patch.object(LojaSerializer, "validate", autospec=True, side_effect=trocar_plano_no_meio):
            r = self.client.patch("/api/auth/eu/", {"nome": "Nome Novo", "telefone": "86988887777"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(admin.loja.plano, "completo")  # a instância em memória continuava velha
        loja.refresh_from_db()
        self.assertEqual((loja.nome, loja.telefone), ("Nome Novo", "86988887777"))
        self.assertEqual((loja.plano, loja.limite_os_mes, loja.limite_usuarios), ("basico", 0, 7))


class CompletoComExcecaoZeroTest(APITestCase):
    """Loja como a do Arthur depois da migration 0015: tudo como antes dos planos."""

    def setUp(self):
        self.loja = Loja.objects.create(nome="Loja Antiga", **COMO_ANTES_DOS_PLANOS)
        self.admin = Usuario.objects.create_user("admin_a", password=SENHA, loja=self.loja, cargo="admin")
        Peca.objects.create(loja=self.loja, nome="Tela", preco=100, quantidade=1, minimo=2)
        self.client.force_authenticate(user=self.admin)

    def test_comporta_como_antes(self):
        self.assertEqual(self.client.get("/api/auth/eu/").data["permissoes"], TODAS)
        for url in ("/api/lancamentos/", "/api/lancamentos/resumo/", "/api/pecas/", "/api/exportar/clientes/",
                    "/api/exportar/pecas/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
        painel = self.client.get("/api/dashboard/").data
        self.assertEqual(painel["estoque_baixo"], 1)
        self.assertIn("saldo_mes", painel)
        for i in range(6):  # mais que o limite do completo (3): a exceção 0 libera
            r = self.client.post("/api/usuarios/", {"username": f"u{i}", "senha": SENHA, "cargo": "tecnico"}, format="json")
            self.assertEqual(r.status_code, 201, r.data)
