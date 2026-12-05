from django.urls import path

from . import views

app_name = "integracao"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("nova/", views.nova, name="nova"),
    path("<int:pk>/sincronizar/", views.sincronizar, name="sincronizar"),
    path("cron/", views.cron, name="cron"),
]
