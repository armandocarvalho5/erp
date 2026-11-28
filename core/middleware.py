from .models import Membro

SESSAO_EMPRESA = "empresa_id"


class EmpresaAtivaMiddleware:
    """Define request.membro e request.empresa para o usuário logado.

    A empresa ativa fica na sessão. Se a sessão não tiver uma empresa válida
    para o usuário, usa a primeira empresa ativa em que ele é membro.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.membro = None
        request.empresa = None

        if request.user.is_authenticated:
            membros = Membro.objects.select_related("empresa").filter(
                usuario=request.user, ativo=True, empresa__ativa=True
            )
            empresa_id = request.session.get(SESSAO_EMPRESA)
            membro = membros.filter(empresa_id=empresa_id).first() if empresa_id else None
            if membro is None:
                membro = membros.first()
            if membro is not None:
                request.membro = membro
                request.empresa = membro.empresa
                request.session[SESSAO_EMPRESA] = membro.empresa_id

        return self.get_response(request)
