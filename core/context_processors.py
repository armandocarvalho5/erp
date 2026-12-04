from django.urls import reverse

from .permissoes import LEITURA, MODULOS, NIVEIS, PERFIS, pode

ROTULOS_MODULOS = {
    "cadastros": "Cadastros",
    "vendas": "Vendas",
    "financeiro": "Financeiro",
    "conciliacao": "Conciliação",
    "estoque": "Estoque",
    "relatorios": "Relatórios",
    "configuracoes": "Configurações",
}


def empresa_ativa(request):
    membro = getattr(request, "membro", None)
    membros = []
    menu = []
    if request.user.is_authenticated:
        membros = request.user.membros.select_related("empresa").filter(ativo=True)
    if membro is not None:
        menu.append({"rotulo": "Início", "url": reverse("dashboard"), "icone": "grid", "liberado": True})
        urls = {
            "cadastros": reverse("cadastros:lista"),
            "vendas": reverse("vendas:lista"),
            "estoque": reverse("estoque:lista"),
            "relatorios": reverse("relatorios:painel"),
            "financeiro": reverse("financeiro:lancamentos"),
            "conciliacao": reverse("conciliacao:painel"),
            "configuracoes": reverse("usuarios"),
        }
        for modulo in MODULOS:
            url = urls.get(modulo, "#")
            menu.append({
                "rotulo": ROTULOS_MODULOS[modulo],
                "url": url,
                "icone": modulo,
                "liberado": pode(membro, modulo, LEITURA),
                "ativo": url != "#" and request.path.startswith(url),
            })
    return {
        "membro_atual": membro,
        "empresa_atual": getattr(request, "empresa", None),
        "minhas_empresas": membros,
        "menu_principal": menu,
        "perfil_nome": PERFIS.get(membro.perfil, "") if membro else "",
        "niveis": NIVEIS,
    }
