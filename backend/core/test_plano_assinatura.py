"""Assinatura do cliente na OS: só no básico e no completo (o grátis não tem PDF nem notinha onde ela sai)."""
import base64
import shutil
import tempfile
from io import BytesIO

from django.test import override_settings
from PIL import Image

from . import planos
from .models import Cliente, Loja, OrdemServico, Usuario
from .test_planos_travas import SENHA, BasePlano
from .tests import COMO_ANTES_DOS_PLANOS

MEDIA = tempfile.mkdtemp(prefix="osgpu-assinatura-test-")


def tearDownModule():
    shutil.rmtree(MEDIA, ignore_errors=True)


def assinatura_png():
    buf = BytesIO()
    Image.new("RGBA", (100, 50), (0, 0, 0, 0)).save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


@override_settings(MEDIA_ROOT=MEDIA)
class AssinaturaPorPlanoTest(BasePlano):
    def os_da(self, loja):
        return OrdemServico.objects.create(loja=loja, cliente=Cliente.objects.filter(loja=loja).first()
                                           or Cliente.objects.create(loja=loja, nome="C"),
                                           defeito="x", categoria="celular", tipo_aparelho="Celular")

    def assinar(self, os_):
        return self.client.post(f"/api/os/{os_.id}/assinar/", {"assinatura": assinatura_png()}, format="json")

    def test_catalogo(self):
        self.assertNotIn("assinatura", planos.PLANOS["gratis"]["recursos"])
        self.assertIn("assinatura", planos.PLANOS["basico"]["recursos"])
        self.assertIn("assinatura", planos.PLANOS["completo"]["recursos"])

    def test_gratis_nao_assina_e_a_os_continua_igual(self):
        os_ = self.os_da(self.lojas["gratis"])
        self.entrar("gratis")
        self.assert_plano(self.assinar(os_))
        os_.refresh_from_db()
        self.assertFalse(os_.assinatura)
        self.assertEqual(self.client.get(f"/api/os/{os_.id}/").status_code, 200)  # ver a OS continua

    def test_basico_e_completo_assinam(self):
        for plano in ("basico", "completo"):
            with self.subTest(plano=plano):
                os_ = self.os_da(self.lojas[plano])
                self.entrar(plano)
                r = self.assinar(os_)
                self.assertEqual(r.status_code, 200, r.data)
                self.assertTrue(r.data["assinatura"])

    def test_loja_como_antes_dos_planos_assina(self):
        loja = Loja.objects.create(nome="Antiga", **COMO_ANTES_DOS_PLANOS)
        self.client.force_authenticate(user=Usuario.objects.create_user("admin_a", password=SENHA, loja=loja, cargo="admin"))
        r = self.assinar(self.os_da(loja))
        self.assertEqual(r.status_code, 200, r.data)
