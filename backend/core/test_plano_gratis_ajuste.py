"""Ajuste do plano grátis: sem PDF/impressão e sem administração (Ajustes e Usuários); troca de senha livre;
loja nova com termo de garantia vazio."""
from io import StringIO

from django.contrib.auth.hashers import make_password
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase
from rest_framework.test import APITestCase

from . import planos
from .funcoes import TODAS
from .models import Cliente, ItemChecklist, Loja, OrdemServico, Usuario
from .test_planos_travas import SENHA, BasePlano
from .tests import COMO_ANTES_DOS_PLANOS

TERMO_ANTIGO = "Garantia de 90 dias sobre o serviço executado. Não cobre mau uso, queda ou contato com líquidos."


class CatalogoAjusteTest(APITestCase):
    def test_gratis_sem_pdf_e_sem_administracao(self):
        gratis = set(planos.PLANOS["gratis"]["recursos"])
        self.assertEqual(gratis, {"os", "clientes", "servicos", "link_cliente", "whatsapp"})
        basico = set(planos.PLANOS["basico"]["recursos"])
        self.assertTrue({"pdf", "ajustes"} <= basico)
        self.assertNotIn("administracao", basico)   # básico: Ajustes só com plano e senha
        self.assertNotIn("exportar", basico)
        self.assertTrue({"pdf", "ajustes", "administracao"} <= set(planos.PLANOS["completo"]["recursos"]))
        self.assertEqual(planos.PLANOS["completo"]["recursos"], planos.TODOS)
        self.assertEqual(planos.RECURSO_DA_FUNCAO["loja.configurar"], "administracao")


class PdfTest(BasePlano):
    def test_pdf_por_plano(self):
        for plano, esperado in (("gratis", 403), ("basico", 200), ("completo", 200)):
            with self.subTest(plano=plano):
                loja = self.lojas[plano]
                os_ = OrdemServico.objects.create(loja=loja, cliente=Cliente.objects.get(loja=loja), defeito="x",
                                                  categoria="celular", tipo_aparelho="Celular")
                self.entrar(plano)
                r = self.client.get(f"/api/os/{os_.id}/pdf/")
                if esperado == 403:
                    self.assert_plano(r)
                    # o resto da OS continua: ver, WhatsApp e link do cliente
                    self.assertEqual(self.client.get(f"/api/os/{os_.id}/").status_code, 200)
                    self.assertEqual(self.client.get(f"/api/os/{os_.id}/whatsapp/").status_code, 200)
                    self.assertEqual(self.client.get(f"/api/publico/os/{os_.token}/").status_code, 200)
                else:
                    self.assertEqual(r.status_code, 200)
                    self.assertEqual(r["Content-Type"], "application/pdf")


class AdministracaoTest(BasePlano):
    def rotas_admin(self, plano):
        """(descrição, resposta) de cada rota de administração, chamadas como admin da loja."""
        loja = self.lojas[plano]
        item = ItemChecklist.objects.create(loja=loja, categoria="celular", nome="Liga", ordem=1)
        outro = Usuario.objects.create_user(f"tec_{plano}", password=SENHA, loja=loja, cargo="tecnico")
        self.entrar(plano)
        c = self.client
        return [
            # telefone é da administração (o básico só altera nome e termo: veja test_plano_basico_nome.py)
            ("patch eu", c.patch("/api/auth/eu/", {"telefone": "86977776666"}, format="json")),
            ("listar usuarios", c.get("/api/usuarios/")),
            ("ver usuario", c.get(f"/api/usuarios/{outro.id}/")),
            ("editar usuario", c.patch(f"/api/usuarios/{outro.id}/", {"telefone": "86999990000"}, format="json")),
            ("catalogo funcoes", c.get("/api/funcoes/")),
            ("criar checklist", c.post("/api/checklist-itens/", {"categoria": "celular", "nome": "Tela"}, format="json")),
            ("editar checklist", c.patch(f"/api/checklist-itens/{item.id}/", {"nome": "Liga?"}, format="json")),
            ("reordenar checklist", c.post("/api/checklist-itens/reordenar/", {"categoria": "celular", "ids": [item.id]},
                                           format="json")),
            ("excluir checklist", c.delete(f"/api/checklist-itens/{item.id}/")),
        ]

    def test_gratis_e_basico_recebem_403_plano_e_nada_muda(self):
        for plano in ("gratis", "basico"):
            for nome, r in self.rotas_admin(plano):
                with self.subTest(plano=plano, rota=nome):
                    self.assert_plano(r)
            loja = self.lojas[plano]
            loja.refresh_from_db()
            self.assertEqual(loja.nome, f"Loja {plano}")
            self.assertEqual(Usuario.objects.get(username=f"tec_{plano}").telefone, "")
            self.assertEqual(list(ItemChecklist.objects.filter(loja=loja).values_list("nome", flat=True)), ["Liga"])

    def test_completo_funciona(self):
        for nome, r in self.rotas_admin("completo"):
            with self.subTest(rota=nome):
                self.assertIn(r.status_code, (200, 201, 204), getattr(r, "data", None))

    def test_basico_ve_plano_e_troca_senha_mas_nao_administra(self):
        self.entrar("basico")
        eu = self.client.get("/api/auth/eu/").data
        self.assertIn("ajustes", eu["loja"]["recursos"])
        self.assertNotIn("administracao", eu["loja"]["recursos"])
        self.assertNotIn("loja.configurar", eu["permissoes"])   # some o formulário de dados e logotipo
        self.assertNotIn("dados.exportar", eu["permissoes"])    # some Exportar dados
        self.assert_plano(self.client.get("/api/exportar/clientes/"))
        r = self.client.post("/api/auth/trocar-senha/", {"senha_atual": SENHA, "nova_senha": "OutraSenha456"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)

    def test_gratis_continua_lendo_o_que_precisa(self):
        self.entrar("gratis")
        eu = self.client.get("/api/auth/eu/")
        self.assertEqual(eu.status_code, 200)
        self.assertNotIn("loja.configurar", eu.data["permissoes"])
        self.assertNotIn("administracao", eu.data["loja"]["recursos"])
        self.assertEqual(self.client.get("/api/checklist-itens/?categoria=celular").status_code, 200)  # Nova OS usa

    def test_nao_admin_continua_bloqueado_como_antes(self):
        tec = Usuario.objects.create_user("tec_c", password=SENHA, loja=self.lojas["completo"], cargo="tecnico")
        self.client.force_authenticate(user=tec)
        r = self.client.get("/api/usuarios/")
        self.assertEqual(r.status_code, 403)
        self.assertNotIn("code", r.data)  # é o bloqueio de "só administrador", não o do plano


class TrocaDeSenhaTest(BasePlano):
    def test_gratis_troca_a_propria_senha(self):
        for plano in ("gratis", "completo"):
            with self.subTest(plano=plano):
                self.entrar(plano)
                r = self.client.post("/api/auth/trocar-senha/", {"senha_atual": SENHA, "nova_senha": "OutraSenha456"},
                                     format="json")
                self.assertEqual(r.status_code, 200, r.data)
                self.assertTrue(Usuario.objects.get(pk=self.admins[plano].pk).check_password("OutraSenha456"))

    def test_tecnico_do_gratis_tambem(self):
        tec = Usuario.objects.create_user("tec_g", password=SENHA, loja=self.lojas["gratis"], cargo="tecnico")
        self.client.force_authenticate(user=tec)
        r = self.client.post("/api/auth/trocar-senha/", {"senha_atual": SENHA, "nova_senha": "OutraSenha456"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)


class ComoAntesDosPlanosTest(APITestCase):
    """Loja como a do Arthur (completo, limites 0): PDF e administração como antes."""

    def setUp(self):
        self.loja = Loja.objects.create(nome="Loja Antiga", termo_garantia=TERMO_ANTIGO, **COMO_ANTES_DOS_PLANOS)
        self.admin = Usuario.objects.create_user("admin_a", password=SENHA, loja=self.loja, cargo="admin")
        self.os = OrdemServico.objects.create(loja=self.loja, cliente=Cliente.objects.create(loja=self.loja, nome="C"),
                                              defeito="x", categoria="celular", tipo_aparelho="Celular")
        self.client.force_authenticate(user=self.admin)

    def test_tudo_como_antes(self):
        eu = self.client.get("/api/auth/eu/").data
        self.assertEqual(eu["permissoes"], TODAS)
        self.assertEqual(eu["loja"]["recursos"], planos.TODOS)
        self.assertEqual(eu["loja"]["termo_garantia"], TERMO_ANTIGO)
        self.assertEqual(self.client.get(f"/api/os/{self.os.id}/pdf/").status_code, 200)
        self.assertEqual(self.client.patch("/api/auth/eu/", {"telefone": "86911112222"}, format="json").status_code, 200)
        self.assertEqual(self.client.get("/api/usuarios/").status_code, 200)
        self.assertEqual(self.client.get("/api/funcoes/").status_code, 200)
        for i in range(5):  # sem limite de usuários
            r = self.client.post("/api/usuarios/", {"username": f"u{i}", "senha": SENHA, "cargo": "tecnico"}, format="json")
            self.assertEqual(r.status_code, 201, r.data)
        r = self.client.post("/api/checklist-itens/", {"categoria": "celular", "nome": "Tela"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.loja.refresh_from_db()
        self.assertEqual(self.loja.termo_garantia, TERMO_ANTIGO)  # o PATCH de telefone não mexe no termo


class TermoGarantiaTest(APITestCase):
    def test_loja_nova_nasce_sem_termo(self):
        self.assertEqual(Loja.objects.create(nome="Nova").termo_garantia, "")
        call_command("criar_loja", nome_loja="Pelo comando", usuario="dono", nome="Dono", senha=SENHA, stdout=StringIO())
        loja = Usuario.objects.get(username="dono").loja
        self.assertEqual(loja.termo_garantia, "")
        self.client.force_authenticate(user=Usuario.objects.get(username="dono"))
        self.assertEqual(self.client.get("/api/auth/eu/").data["loja"]["termo_garantia"], "")


class MigracaoTermoGarantiaTest(TransactionTestCase):
    """A 0016 só muda o padrão: lojas existentes mantêm o termo gravado (inclusive o texto antigo padrão)."""
    migrate_from = [("core", "0015_loja_plano")]
    migrate_to = [("core", "0016_loja_termo_garantia_vazio")]

    def setUp(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        antigo = executor.loader.project_state(self.migrate_from).apps
        LojaA = antigo.get_model("core", "Loja")
        UsuarioA = antigo.get_model("core", "Usuario")
        padrao = LojaA.objects.create(nome="Com termo padrão antigo", plano="completo", limite_os_mes=0, limite_usuarios=0)
        propria = LojaA.objects.create(nome="Com termo próprio", termo_garantia="Garantia de 30 dias.", plano="completo")
        vazia = LojaA.objects.create(nome="Sem termo", termo_garantia="", plano="basico")
        UsuarioA.objects.create(username="ana", password=make_password(SENHA), loja=padrao, cargo="admin")
        self.ids = {"padrao": padrao.pk, "propria": propria.pk, "vazia": vazia.pk}

    def tearDown(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDown()

    def test_termos_existentes_nao_mudam(self):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(self.migrate_to)
        # Os modelos abaixo são os atuais: segue até a última migration (as posteriores também são aditivas).
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())
        termos = dict(Loja.objects.values_list("pk", "termo_garantia"))
        self.assertEqual(termos[self.ids["padrao"]], TERMO_ANTIGO)
        self.assertEqual(termos[self.ids["propria"]], "Garantia de 30 dias.")
        self.assertEqual(termos[self.ids["vazia"]], "")
        self.assertEqual(Loja.objects.get(pk=self.ids["padrao"]).plano, "completo")
        self.assertEqual(Usuario.objects.get(username="ana").loja_id, self.ids["padrao"])
        self.assertEqual(Loja.objects.create(nome="Depois da 0016").termo_garantia, "")
