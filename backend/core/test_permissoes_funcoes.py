from io import BytesIO

from openpyxl import load_workbook

from .models import Cliente, Lancamento, OrdemServico, Servico, Usuario
from .tests import BaseTeste


class SemFuncoesTest(BaseTeste):
    """Usuário sem nenhuma caixinha marcada: só consulta o básico da loja."""

    def setUp(self):
        super().setUp()
        self.zero = Usuario.objects.create_user("zero", password="SenhaForte123", loja=self.loja, cargo="tecnico")
        self.os = self.criar_os()  # sem técnico: visível para ele
        self.autenticar(self.zero)

    def test_consulta_basica_liberada(self):
        self.assertEqual(self.client.get("/api/os/").status_code, 200)
        self.assertEqual(self.client.get(f"/api/os/{self.os.id}/").status_code, 200)
        self.assertEqual(self.client.get("/api/clientes/").status_code, 200)
        self.assertEqual(self.client.get("/api/pecas/").status_code, 200)
        self.assertEqual(self.client.get("/api/servicos/").status_code, 200)
        self.assertEqual(self.client.get("/api/checklist-itens/?categoria=celular").status_code, 200)

    def test_ordens_de_servico_bloqueadas(self):
        r = self.client.post("/api/os/", {"cliente": self.cliente.id, "defeito": "x", "categoria": "celular"}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.patch(f"/api/os/{self.os.id}/", {"laudo": "x"}, format="json").status_code, 403)
        self.assertEqual(self.client.post(f"/api/os/{self.os.id}/status/", {"status": "em_servico"}, format="json").status_code, 403)
        self.assertEqual(self.adicionar_item(self.os.id).status_code, 403)
        self.assertEqual(self.client.post(f"/api/os/{self.os.id}/pagar/", {}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(f"/api/os/{self.os.id}/").status_code, 403)
        self.assertTrue(OrdemServico.objects.filter(pk=self.os.pk).exists())

    def test_cadastros_bloqueados(self):
        self.assertEqual(self.client.post("/api/clientes/", {"nome": "X"}, format="json").status_code, 403)
        self.assertEqual(self.client.patch(f"/api/clientes/{self.cliente.id}/", {"nome": "Y"}, format="json").status_code, 403)
        self.assertEqual(self.client.patch(f"/api/pecas/{self.peca.id}/", {"preco": "1"}, format="json").status_code, 403)
        self.assertEqual(self.client.post("/api/servicos/", {"nome": "Troca"}, format="json").status_code, 403)
        r = self.client.post("/api/checklist-itens/", {"categoria": "celular", "nome": "Novo"}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.patch("/api/auth/eu/", {"nome": "Hack"}, format="json").status_code, 403)
        self.loja.refresh_from_db()
        self.assertEqual(self.loja.nome, "Loja A")

    def test_financeiro_e_exportacao_bloqueados(self):
        self.assertEqual(self.client.get("/api/lancamentos/").status_code, 403)
        self.assertEqual(self.client.get("/api/lancamentos/resumo/").status_code, 403)
        r = self.client.post("/api/lancamentos/", {"tipo": "saida", "descricao": "x", "valor": "1"}, format="json")
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.get("/api/exportar/clientes/").status_code, 403)
        self.assertEqual(self.client.get("/api/exportar/pecas/").status_code, 403)

    def test_painel_sem_valores_em_dinheiro(self):
        d = self.client.get("/api/dashboard/").data
        self.assertIn("abertas", d)
        for campo in ("entradas_mes", "saidas_mes", "saldo_mes", "a_receber"):
            self.assertNotIn(campo, d)

    def test_custos_ocultos(self):
        self.autenticar(self.admin)
        self.adicionar_item(self.os.id, tipo="peca", peca=self.peca.id, quantidade=1)
        self.autenticar(self.zero)
        os_ = self.client.get(f"/api/os/{self.os.id}/").data
        self.assertNotIn("custo", os_)
        self.assertNotIn("lucro", os_)
        self.assertNotIn("custo_unitario", os_["itens"][0])
        self.assertNotIn("custo", self.client.get(f"/api/pecas/{self.peca.id}/").data)

    def test_ve_so_as_proprias_os_sem_ver_todas(self):
        de_outro = self.criar_os(tecnico=self.tecnico)
        self.assertEqual(self.client.get(f"/api/os/{de_outro.id}/").status_code, 404)


class FuncaoLiberaAcaoTest(BaseTeste):
    """Cada caixinha libera só a ação dela."""

    def setUp(self):
        super().setUp()
        self.u = Usuario.objects.create_user("u", password="SenhaForte123", loja=self.loja, cargo="atendente")
        self.autenticar(self.u)

    def dar(self, *funcoes):
        self.u.funcoes = list(funcoes)
        self.u.save(update_fields=["funcoes"])

    def test_os_criar_permite_abrir_os_e_cadastrar_cliente(self):
        self.dar("os.criar")
        self.assertEqual(self.client.post("/api/clientes/", {"nome": "Novo"}, format="json").status_code, 201)
        self.criar_os_api()
        c = Cliente.objects.get(nome="Novo")
        self.assertEqual(self.client.patch(f"/api/clientes/{c.id}/", {"nome": "Z"}, format="json").status_code, 403)

    def test_os_editar_nao_permite_excluir_nem_receber(self):
        self.dar("os.editar")
        os_ = self.criar_os()
        self.assertEqual(self.adicionar_item(os_.id).status_code, 201)
        self.assertEqual(self.client.post(f"/api/os/{os_.id}/status/", {"status": "em_servico"}, format="json").status_code, 200)
        self.assertEqual(self.client.post(f"/api/os/{os_.id}/pagar/", {}, format="json").status_code, 403)
        self.assertEqual(self.client.delete(f"/api/os/{os_.id}/").status_code, 403)

    def test_os_receber_registra_pagamento(self):
        self.dar("os.receber")
        os_ = self.criar_os()
        os_.itens.create(descricao="Mão de obra", valor_unitario=100, quantidade=1)
        self.assertEqual(self.client.post(f"/api/os/{os_.id}/pagar/", {"forma": "pix"}, format="json").status_code, 200)
        self.assertEqual(Lancamento.objects.filter(os=os_).count(), 1)

    def test_os_excluir(self):
        self.dar("os.excluir")
        os_ = self.criar_os()
        self.assertEqual(self.client.delete(f"/api/os/{os_.id}/").status_code, 204)

    def test_ver_todas(self):
        de_outro = self.criar_os(tecnico=self.tecnico)
        self.assertEqual(self.client.get(f"/api/os/{de_outro.id}/").status_code, 404)
        self.dar("os.ver_todas")
        self.assertEqual(self.client.get(f"/api/os/{de_outro.id}/").status_code, 200)

    def test_financeiro_ver_sem_lancar(self):
        self.dar("financeiro.ver")
        self.assertEqual(self.client.get("/api/lancamentos/").status_code, 200)
        self.assertIn("saldo_mes", self.client.get("/api/dashboard/").data)
        r = self.client.post("/api/lancamentos/", {"tipo": "saida", "descricao": "x", "valor": "1"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_financeiro_lancar(self):
        self.dar("financeiro.ver", "financeiro.lancar")
        r = self.client.post("/api/lancamentos/", {"tipo": "saida", "descricao": "x", "valor": "1"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.client.delete(f"/api/lancamentos/{r.data['id']}/").status_code, 204)

    def test_estoque_sem_custo_nao_altera_custo(self):
        self.dar("estoque.editar")
        r = self.client.patch(f"/api/pecas/{self.peca.id}/", {"preco": "150", "custo": "1"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.peca.refresh_from_db()
        self.assertEqual(float(self.peca.preco), 150.0)
        self.assertEqual(float(self.peca.custo), 30.0)  # campo oculto: o valor enviado é ignorado

    def test_servicos_e_loja(self):
        self.dar("servicos.editar", "loja.configurar")
        self.assertEqual(self.client.post("/api/servicos/", {"nome": "Troca", "preco": "50"}, format="json").status_code, 201)
        self.assertTrue(Servico.objects.filter(nome="Troca").exists())
        self.assertEqual(self.client.patch("/api/auth/eu/", {"nome": "Nova"}, format="json").status_code, 200)

    def test_exportar_pecas_sem_custos_nao_tem_coluna_custo(self):
        self.dar("dados.exportar")
        r = self.client.get("/api/exportar/pecas/")
        self.assertEqual(r.status_code, 200)
        ws = load_workbook(BytesIO(r.content)).active
        self.assertNotIn("Custo", [c.value for c in ws[1]])
        self.dar("dados.exportar", "custos.ver")
        ws = load_workbook(BytesIO(self.client.get("/api/exportar/pecas/").content)).active
        self.assertIn("Custo", [c.value for c in ws[1]])


class RevogacaoImediataTest(BaseTeste):
    """Desmarcar uma caixinha vale na hora, mesmo com o token de acesso ainda válido."""

    def test_remover_funcao_bloqueia_na_proxima_requisicao(self):
        u = Usuario.objects.create_user("rita", password="SenhaForte123", loja=self.loja, cargo="atendente",
                                        funcoes=["financeiro.ver"])
        token = self.client.post("/api/auth/login/", {"username": "rita", "password": "SenhaForte123"}, format="json").data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(self.client.get("/api/lancamentos/").status_code, 200)
        u.funcoes = []
        u.save(update_fields=["funcoes"])
        self.assertEqual(self.client.get("/api/lancamentos/").status_code, 403)
