from functools import wraps

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from .permissoes import LEITURA, pode


def requer_empresa(view):
    """Usuário logado precisa ter uma empresa ativa; senão vai criar/escolher uma."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.membro is None:
            messages.info(request, "Crie ou selecione uma empresa para continuar.")
            return redirect("empresas_nova")
        return view(request, *args, **kwargs)

    return wrapper


def requer_permissao(modulo, nivel=LEITURA):
    """Exige que o membro da empresa ativa tenha o nível mínimo no módulo."""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.membro is None:
                return redirect("empresas_nova")
            if not pode(request.membro, modulo, nivel):
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator
