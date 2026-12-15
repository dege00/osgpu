"""Etapa 4: peça avulsa na OS (tipo=peca sem vínculo com o estoque), em todos os planos."""
from decimal import Decimal

from .models import Cliente, ItemOS, OrdemServico, Peca
from .test_planos_travas import BasePlano


class PecaAvulsaTest(BasePlano):
    def setUp(self):
        super().setUp()
        self.os = {p: OrdemServico.objects.create(loja=loja, cliente=Cliente.objects.get(loja=loja), defeito="Tela",
                                                  categoria="celular", tipo_aparelho="Celular", marca="Samsung", modelo="A10")
                   for p, loja in self.lojas.items()}
        self.estoque = {p: Peca.objects.get(loja=loja) for p, loja in self.lojas.items()}  # quantidade 10, custo 30, preço 100

    def avulsa(self, plano, **extra):
        dados = {"os": self.os[plano].id, "tipo": "peca", "descricao": "Conector de carga", "valor_unitario": "50.00",
                 "quantidade": 2}
        dados.update(extra)
        return self.client.post("/api/itens/", dados, format="json")

    def status(self, plano, novo):
        r = self.client.post(f"/api/os/{self.os[plano].id}/status/", {"status": novo}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        return r

    def assert_estoque(self, plano, quantidade):
        self.estoque[plano].refresh_from_db()
        self.assertEqual(self.estoque[plano].quantidade, quantidade)

    # --- criação e validação -------------------------------------------------------------

    def test_gratis_cria_peca_avulsa(self):
        self.entrar("gratis")
        r = self.avulsa("gratis")
        self.assertEqual(r.status_code, 201, r.data)
        item = ItemOS.objects.get(pk=r.data["id"])
        self.assertEqual((item.tipo, item.peca_id, item.descricao), ("peca", None, "Conector de carga"))
        self.assertEqual((item.quantidade, item.valor_unitario, item.custo_unitario), (2, Decimal("50.00"), Decimal("0")))
        self.assert_estoque("gratis", 10)

    def test_peca_avulsa_exige_descricao_e_valor(self):
        self.entrar("gratis")
        self.assertIn("descricao", self.avulsa("gratis", descricao="").data)
        sem_valor = {"os": self.os["gratis"].id, "tipo": "peca", "descricao": "Conector", "quantidade": 1}
        r = self.client.post("/api/itens/", sem_valor, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("valor_unitario", r.data)
        for valor in ("0", "0.00"):
            with self.subTest(valor=valor):
                r = self.avulsa("gratis", valor_unitario=valor)
                self.assertEqual(r.status_code, 400)
                self.assertIn("valor_unitario", r.data)
        self.assertFalse(ItemOS.objects.filter(os=self.os["gratis"]).exists())

    def test_peca_avulsa_nao_aceita_servico(self):
        self.entrar("completo")
        servico = self.client.post("/api/servicos/", {"nome": "Troca", "preco": "10"}, format="json").data
        r = self.avulsa("completo", servico=servico["id"])
        self.assertEqual(r.status_code, 400)
        self.assertIn("servico", r.data)

    # --- totais, lucro e estoque ----------------------------------------------------------

    def test_total_e_lucro_somam_a_peca_avulsa(self):
        self.entrar("completo")
        self.assertEqual(self.avulsa("completo").status_code, 201)  # 2 x 50 = 100, sem custo
        self.client.post("/api/itens/", {"os": self.os["completo"].id, "tipo": "servico", "descricao": "Mão de obra",
                                         "valor_unitario": "30.00"}, format="json")
        r = self.client.get(f"/api/os/{self.os['completo'].id}/")
        self.assertEqual(Decimal(r.data["total"]), Decimal("130.00"))
        self.assertEqual(Decimal(r.data["custo"]), Decimal("0"))
        self.assertEqual(Decimal(r.data["lucro"]), Decimal("130.00"))

    def test_finalizar_cancelar_reabrir_no_gratis_nao_mexe_no_estoque(self):
        self.entrar("gratis")
        self.assertEqual(self.avulsa("gratis").status_code, 201)
        for novo in ("finalizado", "cancelado", "em_servico", "cancelado", "em_analise"):
            with self.subTest(status=novo):
                self.status("gratis", novo)
                self.assert_estoque("gratis", 10)

    def test_avulsa_e_estoque_na_mesma_os_so_a_do_estoque_movimenta(self):
        self.entrar("completo")
        self.assertEqual(self.avulsa("completo").status_code, 201)
        r = self.client.post("/api/itens/", {"os": self.os["completo"].id, "tipo": "peca",
                                             "peca": self.estoque["completo"].id, "quantidade": 3}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assert_estoque("completo", 7)
        self.status("completo", "cancelado")
        self.assert_estoque("completo", 10)   # devolveu só as 3 do estoque
        self.status("completo", "em_servico")
        self.assert_estoque("completo", 7)    # reabriu: baixou só as 3 de novo
        self.status("completo", "finalizado")
        self.assert_estoque("completo", 7)

    def test_editar_e_excluir_peca_avulsa_nao_mexem_no_estoque(self):
        self.entrar("gratis")
        item = self.avulsa("gratis").data
        r = self.client.patch(f"/api/itens/{item['id']}/", {"quantidade": 5, "valor_unitario": "45.00"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual((r.data["quantidade"], Decimal(r.data["valor_unitario"])), (5, Decimal("45.00")))
        self.assert_estoque("gratis", 10)
        r = self.client.patch(f"/api/itens/{item['id']}/", {"valor_unitario": "0"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.client.delete(f"/api/itens/{item['id']}/").status_code, 204)
        self.assert_estoque("gratis", 10)

    def test_excluir_os_com_peca_avulsa(self):
        self.entrar("gratis")
        self.avulsa("gratis")
        self.assertEqual(self.client.delete(f"/api/os/{self.os['gratis'].id}/").status_code, 204)
        self.assert_estoque("gratis", 10)

    # --- saídas: PDF, WhatsApp, link do cliente, pagamento, painel ------------------------

    def test_pdf_whatsapp_e_link_do_cliente(self):
        # PDF saiu do grátis: lá recebe 403 code=plano; no básico o PDF sai com a peça avulsa.
        self.entrar("basico")
        self.avulsa("basico")
        pdf = self.client.get(f"/api/os/{self.os['basico'].id}/pdf/")
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.entrar("gratis")
        self.avulsa("gratis")
        os_ = self.os["gratis"]
        self.assert_plano(self.client.get(f"/api/os/{os_.id}/pdf/"))
        self.status("gratis", "orcamento")
        wpp = self.client.get(f"/api/os/{os_.id}/whatsapp/")
        self.assertEqual(wpp.status_code, 200)
        self.assertIn("R$ 100.00", wpp.data["mensagem"])
        os_.refresh_from_db()
        publico = self.client.get(f"/api/publico/os/{os_.token}/")
        self.assertEqual(publico.status_code, 200)
        self.assertEqual(publico.data["itens"], [{"descricao": "Conector de carga", "quantidade": 2,
                                                  "subtotal": Decimal("100.00")}])

    def test_pagar_os_com_peca_avulsa_no_gratis(self):
        self.entrar("gratis")
        self.avulsa("gratis")
        self.status("gratis", "finalizado")
        r = self.client.post(f"/api/os/{self.os['gratis'].id}/pagar/", {"forma": "pix"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["status"], "pago")

    def test_painel_a_receber_com_peca_avulsa(self):
        self.entrar("completo")
        self.avulsa("completo")
        self.status("completo", "finalizado")
        self.assertEqual(self.client.get("/api/dashboard/").data["a_receber"], Decimal("100.00"))

    # --- peça do estoque: travas e não-regressão ------------------------------------------

    def test_gratis_continua_sem_peca_do_estoque(self):
        self.entrar("gratis")
        r = self.client.post("/api/itens/", {"os": self.os["gratis"].id, "tipo": "peca",
                                             "peca": self.estoque["gratis"].id, "quantidade": 1}, format="json")
        self.assert_plano(r)
        self.assert_estoque("gratis", 10)

    def test_completo_peca_do_estoque_como_antes(self):
        self.entrar("completo")
        r = self.client.post("/api/itens/", {"os": self.os["completo"].id, "tipo": "peca",
                                             "peca": self.estoque["completo"].id, "quantidade": 2}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        item = ItemOS.objects.get(pk=r.data["id"])
        self.assertEqual(item.peca_id, self.estoque["completo"].id)
        self.assertEqual((item.descricao, item.valor_unitario, item.custo_unitario), ("Tela", Decimal("100"), Decimal("30")))
        self.assert_estoque("completo", 8)
        dados = self.client.get(f"/api/os/{self.os['completo'].id}/").data
        self.assertEqual((Decimal(dados["custo"]), Decimal(dados["lucro"])), (Decimal("60"), Decimal("140")))
        r = self.client.post("/api/itens/", {"os": self.os["completo"].id, "tipo": "peca",
                                             "peca": self.estoque["completo"].id, "quantidade": 50}, format="json")
        self.assertEqual(r.status_code, 400)  # estoque insuficiente continua barrando
        self.assertIn("quantidade", r.data)

    def test_item_cuja_peca_foi_excluida_vira_avulso_e_pode_ser_editado(self):
        self.entrar("completo")
        item = self.client.post("/api/itens/", {"os": self.os["completo"].id, "tipo": "peca",
                                                "peca": self.estoque["completo"].id, "quantidade": 1}, format="json").data
        Peca.objects.filter(pk=self.estoque["completo"].id).delete()  # FK SET_NULL
        r = self.client.patch(f"/api/itens/{item['id']}/", {"quantidade": 2}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["quantidade"], 2)
