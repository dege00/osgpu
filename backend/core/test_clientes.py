from rest_framework.test import APITestCase

from .models import Cliente, Loja, OrdemServico, Usuario


class ExcluirClienteTest(APITestCase):
    """OrdemServico.cliente usa PROTECT: excluir cliente com OS deve dar 400, não 500."""

    def setUp(self):
        self.loja = Loja.objects.create(nome="Loja A")
        self.admin = Usuario.objects.create_user("admin", password="SenhaForte123", loja=self.loja, cargo="admin")
        self.cliente = Cliente.objects.create(loja=self.loja, nome="Cliente A")
        self.client.force_authenticate(user=self.admin)

    def test_cliente_com_os_retorna_400_e_nao_apaga(self):
        os_ = OrdemServico.objects.create(loja=self.loja, cliente=self.cliente, defeito="Não liga")
        r = self.client.delete(f"/api/clientes/{self.cliente.id}/")
        self.assertEqual(r.status_code, 400, r.data)
        self.assertIn("1 ordem", r.data["detail"])
        self.assertTrue(Cliente.objects.filter(pk=self.cliente.pk).exists())
        self.assertTrue(OrdemServico.objects.filter(pk=os_.pk).exists())

    def test_cliente_sem_os_e_excluido(self):
        r = self.client.delete(f"/api/clientes/{self.cliente.id}/")
        self.assertEqual(r.status_code, 204)
        self.assertFalse(Cliente.objects.filter(pk=self.cliente.pk).exists())
