from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("entrar/", views.Login.as_view(), name="login"),
    path("sair/", LogoutView.as_view(), name="logout"),
    path("cadastro/", views.cadastro, name="cadastro"),
    path("empresas/nova/", views.empresa_nova, name="empresas_nova"),
    path("empresas/<int:empresa_id>/trocar/", views.empresa_trocar, name="empresa_trocar"),
    path("usuarios/", views.usuarios, name="usuarios"),
    path("usuarios/<int:membro_id>/desativar/", views.usuario_desativar, name="usuario_desativar"),
]
