from django.core.cache import cache

from .tests import BaseTeste


class AjustesCargosTest(BaseTeste):
    """Técnico e atendente acessam Ajustes apenas para trocar a própria senha."""

    def setUp(self):
        super().setUp()
        cache.clear()  # o limite de "senha" (5/min) é por IP e persiste entre testes

    def tearDown(self):
        cache.clear()
        super().tearDown()

    def test_patch_dados_da_loja_recebe_403(self):
        for usuario in (self.tecnico, self.atendente):
            self.autenticar(usuario)
            r = self.client.patch("/api/auth/eu/", {"nome": "Tentativa"}, format="json")
            self.assertEqual(r.status_code, 403, usuario.cargo)

    def test_exportacoes_recebem_403(self):
        for usuario in (self.tecnico, self.atendente):
            self.autenticar(usuario)
            self.assertEqual(self.client.get("/api/exportar/clientes/").status_code, 403, usuario.cargo)
            self.assertEqual(self.client.get("/api/exportar/pecas/").status_code, 403, usuario.cargo)

    def test_troca_da_propria_senha_funciona(self):
        for usuario in (self.tecnico, self.atendente):
            self.autenticar(usuario)
            r = self.client.post(
                "/api/auth/trocar-senha/",
                {"senha_atual": "SenhaForte123", "nova_senha": "NovaSenha123"},
                format="json",
            )
            self.assertEqual(r.status_code, 200, r.data)
            usuario.refresh_from_db()
            self.assertTrue(usuario.check_password("NovaSenha123"), usuario.cargo)
