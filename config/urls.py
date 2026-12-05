from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("cadastros/", include("cadastros.urls")),
    path("vendas/", include("vendas.urls")),
    path("estoque/", include("estoque.urls")),
    path("relatorios/", include("relatorios.urls")),
    path("financeiro/", include("financeiro.urls")),
    path("conciliacao/", include("conciliacao.urls")),
    path("planilhas/", include("integracao.urls")),
    path("", include("core.urls")),
]
