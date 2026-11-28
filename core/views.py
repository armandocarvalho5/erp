from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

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


@login_required
@requer_empresa
def dashboard(request):
    modulos = [
        {
            "nome": nome,
            "nivel": nivel_do_perfil(request.membro.perfil, nome),
        }
        for nome in MODULOS
    ]
    return render(request, "core/dashboard.html", {"modulos": modulos, "NIVEIS": NIVEIS})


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
