from django.urls import path

from . import views

app_name = "cadastros"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("novo/", views.nova, name="nova"),
    path("<int:pk>/editar/", views.editar, name="editar"),
    path("<int:pk>/alternar/", views.alternar_ativo, name="alternar"),
]
