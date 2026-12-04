from django.urls import path

from . import views

app_name = "relatorios"

urlpatterns = [
    path("", views.painel, name="painel"),
    path("dre.csv", views.dre_csv, name="dre_csv"),
    path("fluxo.csv", views.fluxo_csv, name="fluxo_csv"),
]
