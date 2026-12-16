from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views
from .tema import DesbloquearTema, RestaurarTema, TemaView
from .vitrine_views import ProdutoVitrineViewSet, VitrineCapaView, VitrinePreviaView, VitrineServicosView, VitrineView

router = DefaultRouter()
router.register("clientes", views.ClienteViewSet)
router.register("pecas", views.PecaViewSet)
router.register("servicos", views.ServicoViewSet)
router.register("checklist-itens", views.ChecklistItemViewSet)
router.register("os", views.OSViewSet)
router.register("itens", views.ItemOSViewSet, basename="itemos")
router.register("fotos", views.FotoViewSet, basename="fotoos")
router.register("lancamentos", views.LancamentoViewSet)
router.register("usuarios", views.UsuarioViewSet, basename="usuario")
router.register("vitrine/produtos", ProdutoVitrineViewSet, basename="produtovitrine")

urlpatterns = [
    path("auth/login/", views.Login.as_view()),
    path("auth/refresh/", views.Refresh.as_view()),
    path("auth/trocar-senha/", views.TrocarSenha.as_view()),
    path("auth/eu/", views.Eu.as_view()),
    path("exportar/clientes/", views.ExportarClientes.as_view()),
    path("exportar/pecas/", views.ExportarPecas.as_view()),
    path("tema/", TemaView.as_view()),
    path("tema/desbloquear/", DesbloquearTema.as_view()),
    path("tema/restaurar/", RestaurarTema.as_view()),
    path("vitrine/", VitrineView.as_view()),
    path("vitrine/capa/", VitrineCapaView.as_view()),
    path("vitrine/previa/", VitrinePreviaView.as_view()),
    path("vitrine/servicos/", VitrineServicosView.as_view()),
    path("funcoes/", views.catalogo_funcoes),
    path("dashboard/", views.dashboard),
    path("saude/", views.saude),
    path("publico/os/<str:token>/", views.acompanhar),
    path("publico/loja/<slug:slug>/manifest.webmanifest", views.loja_manifest),
    path("publico/loja/<slug:slug>/", views.loja_publica),
    path("", include(router.urls)),
]
