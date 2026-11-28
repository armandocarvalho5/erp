from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("financeiro/", include("financeiro.urls")),
    path("", include("core.urls")),
]
