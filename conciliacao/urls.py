from django.urls import path

from . import views

app_name = "conciliacao"

urlpatterns = [
    path("", views.painel, name="painel"),
    path("importar/", views.importar, name="importar"),
    path("automatica/", views.conciliar_auto, name="automatica"),
    path("<int:pk>/conciliar/", views.conciliar_manual, name="conciliar"),
    path("<int:pk>/criar-lancamento/", views.criar_lancamento, name="criar_lancamento"),
    path("<int:pk>/desconciliar/", views.desconciliar_view, name="desconciliar"),
]
