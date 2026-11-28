from datetime import date

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .dashboard import MESES, PERIODOS, indicadores, intervalo, periodo_anterior, resumir, variacao
from .decorators import requer_empresa, requer_permissao
from .forms import CadastroForm, EmpresaForm, MembroForm
from .middleware import SESSAO_EMPRESA
from .models import Empresa, Membro
from .permissoes import ESCRITA, LEITURA, MODULOS, NIVEIS, PERFIS, nivel_do_perfil


class Login(LoginView):
    template_name = "core/login.html"


def cadastro(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = CadastroForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        usuario = form.save()
        login(request, usuario)
        return redirect("empresas_nova")
    return render(request, "core/cadastro.html", {"form": form})


@login_required
def empresa_nova(request):
    form = EmpresaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        empresa = form.save()
        membro = Membro.objects.create(
            usuario=request.user, empresa=empresa, perfil="administrador"
        )
        request.session[SESSAO_EMPRESA] = empresa.id
        messages.success(request, f"Empresa '{empresa.nome}' criada. Você é o administrador.")
        return redirect("dashboard")
    return render(request, "core/empresa_nova.html", {"form": form})


@login_required
@require_POST
def empresa_trocar(request, empresa_id):
    membro = get_object_or_404(
        Membro, usuario=request.user, empresa_id=empresa_id, ativo=True, empresa__ativa=True
    )
    request.session[SESSAO_EMPRESA] = membro.empresa_id
    return redirect(request.POST.get("next") or "dashboard")


def _inteiro(valor, minimo, maximo, padrao):
    try:
        n = int(valor)
    except (TypeError, ValueError):
        return padrao
    return min(max(n, minimo), maximo)


def _data(valor):
    try:
        return date.fromisoformat(valor) if valor else None
    except ValueError:
        return None


def _kpi(rotulo, atual, anterior, formato="moeda", invertido=False):
    var = variacao(atual, anterior)
    return {
        "rotulo": rotulo,
        "valor": atual,
        "formato": formato,
        "variacao": None if var is None else round(var, 1),
        "positivo": (var is not None) and ((var >= 0) != invertido),
    }


@login_required
@requer_empresa
def dashboard(request):
    hoje = timezone.localdate()
    periodo = request.GET.get("periodo", "mes")
    if periodo not in PERIODOS:
        periodo = "mes"
    ano = _inteiro(request.GET.get("ano"), 2000, 2100, hoje.year)
    mes = _inteiro(request.GET.get("mes"), 1, 12, hoje.month)
    inicio = _data(request.GET.get("inicio"))
    fim = _data(request.GET.get("fim"))
    demo = request.GET.get("demo") == "1"

    ini, fim_periodo = intervalo(periodo, hoje, ano, mes, inicio, fim)
    ant_ini, ant_fim = periodo_anterior(ini, fim_periodo)

    atual = indicadores(request.empresa, ini, fim_periodo, demo)
    anterior = indicadores(request.empresa, ant_ini, ant_fim, demo)
    r_atual, r_ant = resumir(atual), resumir(anterior)

    kpis = [
        _kpi("Receita", r_atual["receita"], r_ant["receita"]),
        _kpi("Despesas", r_atual["despesa"], r_ant["despesa"], invertido=True),
        _kpi("Resultado", r_atual["resultado"], r_ant["resultado"]),
        _kpi("Margem", r_atual["margem"], r_ant["margem"], formato="percentual"),
    ]

    grafico = {
        "rotulos": atual["rotulos"],
        "receitas": atual["receitas"],
        "despesas": atual["despesas"],
    }
    query = request.GET.copy()
    query.pop("demo", None)
    query_base = query.urlencode()

    return render(
        request,
        "core/dashboard.html",
        {
            "periodos": PERIODOS,
            "periodo": periodo,
            "ano": ano,
            "mes": mes,
            "inicio": ini,
            "fim": fim_periodo,
            "anos": range(hoje.year - 4, hoje.year + 2),
            "meses": list(enumerate(MESES, start=1)),
            "kpis": kpis,
            "grafico": grafico,
            "tem_dados": atual["tem_dados"],
            "demo": demo,
            "query_base": query_base,
            "ant_inicio": ant_ini,
            "ant_fim": ant_fim,
        },
    )


@login_required
@requer_empresa
@requer_permissao("configuracoes", ESCRITA)
def usuarios(request):
    empresa = request.empresa
    form = MembroForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        membro = form.salvar(empresa)
        messages.success(request, f"{membro.usuario.username} agora é {membro.get_perfil_display()}.")
        return redirect("usuarios")
    membros = Membro.objects.filter(empresa=empresa).select_related("usuario")
    return render(
        request,
        "core/usuarios.html",
        {"form": form, "membros": membros, "perfis": PERFIS},
    )


@login_required
@requer_empresa
@requer_permissao("configuracoes", ESCRITA)
@require_POST
def usuario_desativar(request, membro_id):
    membro = get_object_or_404(Membro, id=membro_id, empresa=request.empresa)
    if membro.usuario_id == request.user.id:
        messages.error(request, "Você não pode desativar o próprio acesso.")
    else:
        membro.ativo = False
        membro.save(update_fields=["ativo"])
        messages.success(request, f"Acesso de {membro.usuario.username} desativado.")
    return redirect("usuarios")
