from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from core.vitrine_pagina import pagina_vitrine

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("core.urls")),
    path("vitrine/", pagina_vitrine),  # sem apelido: "Loja não encontrada"
    path("vitrine/<str:apelido>/", pagina_vitrine, name="vitrine"),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
