from django.conf import settings
from django.test import SimpleTestCase

ARQUIVOS_SEM_BOM = [
    "config/settings.py", "config/envlocal.py", "core/tema.py", "core/urls.py",
    "core/test_envlocal.py", "core/management/commands/gerar_senha_tema.py",
]


class CodificacaoTest(SimpleTestCase):
    """Evita que uma cópia entre Windows e VPS volte a corromper acentos ou inserir BOM."""

    def test_arquivos_utf8_sem_bom_e_sem_caractere_corrompido(self):
        for rel in ARQUIVOS_SEM_BOM:
            with self.subTest(arquivo=rel):
                bruto = (settings.BASE_DIR / rel).read_bytes()
                self.assertFalse(bruto.startswith(b"\xef\xbb\xbf"), "arquivo com BOM")
                self.assertNotIn("�", bruto.decode("utf-8"))

    def test_mensagem_da_secret_key_legivel(self):
        texto = (settings.BASE_DIR / "config" / "settings.py").read_text(encoding="utf-8")
        self.assertIn("aleatória (mínimo 32 caracteres)", texto)
