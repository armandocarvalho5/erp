from django.urls import path

from . import views

app_name = "financeiro"

urlpatterns = [
    path("", views.lancamentos, name="lancamentos"),
    path("novo/", views.lancamento_novo, name="lancamento_novo"),
    path("<int:pk>/baixar/", views.lancamento_baixar, name="lancamento_baixar"),
    path("<int:pk>/excluir/", views.lancamento_excluir, name="lancamento_excluir"),
    path("categorias/", views.categorias, name="categorias"),
    path("contas/", views.contas, name="contas"),
]
