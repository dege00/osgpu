import os
import runpy
from unittest import mock

from django.test import SimpleTestCase


class ConfiguracaoCacheTest(SimpleTestCase):
    """O throttle do DRF depende de um cache compartilhado entre os workers do Gunicorn."""

    def _carregar_settings(self, **env):
        with mock.patch.dict(os.environ, env, clear=False):
            if "POSTGRES_DB" not in env:
                os.environ.pop("POSTGRES_DB", None)
            return runpy.run_module("config.settings", run_name="settings_teste")

    def test_producao_usa_cache_no_banco(self):
        conf = self._carregar_settings(POSTGRES_DB="assistec")
        self.assertEqual(conf["CACHES"]["default"]["BACKEND"], "django.core.cache.backends.db.DatabaseCache")
        self.assertEqual(conf["CACHES"]["default"]["LOCATION"], "django_cache")

    def test_desenvolvimento_usa_cache_em_memoria(self):
        conf = self._carregar_settings()
        self.assertEqual(conf["CACHES"]["default"]["BACKEND"], "django.core.cache.backends.locmem.LocMemCache")

    def test_dockerfile_cria_tabela_de_cache_no_boot(self):
        from django.conf import settings
        dockerfile = (settings.BASE_DIR / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("createcachetable", dockerfile)
