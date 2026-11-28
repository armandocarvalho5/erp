def empresa_ativa(request):
    membro = getattr(request, "membro", None)
    membros = []
    if request.user.is_authenticated:
        membros = request.user.membros.select_related("empresa").filter(ativo=True)
    return {
        "membro_atual": membro,
        "empresa_atual": getattr(request, "empresa", None),
        "minhas_empresas": membros,
    }
