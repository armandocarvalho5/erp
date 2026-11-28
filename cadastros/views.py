from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from core.decorators import requer_empresa, requer_permissao
from core.permissoes import ESCRITA, LEITURA, pode

from .forms import PessoaForm
from .models import Pessoa


@login_required
@requer_empresa
@requer_permissao("cadastros", LEITURA)
def lista(request):
    qs = Pessoa.objects.da_empresa(request.empresa)
    q = request.GET.get("q", "").strip()
    tipo = request.GET.get("tipo", "")
    situacao = request.GET.get("situacao", "ativos")
    if q:
        qs = qs.filter(Q(nome__icontains=q) | Q(documento__icontains=q) | Q(email__icontains=q))
    if tipo in dict(Pessoa.TIPOS):
        qs = qs.filter(tipo=tipo)
    if situacao == "ativos":
        qs = qs.filter(ativo=True)
    elif situacao == "inativos":
        qs = qs.filter(ativo=False)
    return render(request, "cadastros/lista.html", {
        "pessoas": qs[:300],
        "q": q,
        "tipo": tipo,
        "situacao": situacao,
        "tipos": Pessoa.TIPOS,
        "pode_editar": pode(request.membro, "cadastros", ESCRITA),
    })


@login_required
@requer_empresa
@requer_permissao("cadastros", ESCRITA)
def nova(request):
    form = PessoaForm(request.POST or None, empresa=request.empresa)
    if request.method == "POST" and form.is_valid():
        pessoa = form.save(commit=False)
        pessoa.empresa = request.empresa
        pessoa.save()
        messages.success(request, f"{pessoa.nome} cadastrado.")
        return redirect("cadastros:lista")
    return render(request, "cadastros/pessoa_form.html", {"form": form, "titulo": "Novo cadastro"})


@login_required
@requer_empresa
@requer_permissao("cadastros", ESCRITA)
def editar(request, pk):
    pessoa = get_object_or_404(Pessoa, pk=pk, empresa=request.empresa)
    form = PessoaForm(request.POST or None, instance=pessoa, empresa=request.empresa)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Cadastro atualizado.")
        return redirect("cadastros:lista")
    return render(request, "cadastros/pessoa_form.html", {"form": form, "titulo": pessoa.nome})


@login_required
@requer_empresa
@requer_permissao("cadastros", ESCRITA)
@require_POST
def alternar_ativo(request, pk):
    pessoa = get_object_or_404(Pessoa, pk=pk, empresa=request.empresa)
    pessoa.ativo = not pessoa.ativo
    pessoa.save(update_fields=["ativo"])
    messages.success(request, f"{pessoa.nome} {'ativado' if pessoa.ativo else 'inativado'}.")
    return redirect(reverse("cadastros:lista"))
