from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.decorators import requer_empresa, requer_permissao
from core.permissoes import ESCRITA, LEITURA, pode

from . import services
from .forms import MovimentoForm, ProdutoForm
from .models import Produto


@login_required
@requer_empresa
@requer_permissao("estoque", LEITURA)
def lista(request):
    qs = Produto.objects.da_empresa(request.empresa)
    q = request.GET.get("q", "").strip()
    situacao = request.GET.get("situacao", "ativos")
    if q:
        qs = qs.filter(Q(nome__icontains=q) | Q(codigo__icontains=q))
    if situacao == "ativos":
        qs = qs.filter(ativo=True)
    elif situacao == "inativos":
        qs = qs.filter(ativo=False)
    produtos = list(qs[:300])
    for p in produtos:
        p.saldo_atual = p.saldo
        p.abaixo_zero = p.controla_estoque and p.saldo_atual < 0
    return render(request, "estoque/lista.html", {
        "produtos": produtos,
        "q": q,
        "situacao": situacao,
        "pode_editar": pode(request.membro, "estoque", ESCRITA),
    })


@login_required
@requer_empresa
@requer_permissao("estoque", ESCRITA)
def novo(request):
    form = ProdutoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        produto = form.save(commit=False)
        produto.empresa = request.empresa
        produto.save()
        messages.success(request, f"Produto {produto.nome} cadastrado.")
        return redirect("estoque:detalhe", pk=produto.pk)
    return render(request, "estoque/produto_form.html", {"form": form, "titulo": "Novo produto"})


@login_required
@requer_empresa
@requer_permissao("estoque", ESCRITA)
def editar(request, pk):
    produto = get_object_or_404(Produto, pk=pk, empresa=request.empresa)
    form = ProdutoForm(request.POST or None, instance=produto)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Produto atualizado.")
        return redirect("estoque:detalhe", pk=produto.pk)
    return render(request, "estoque/produto_form.html", {"form": form, "titulo": produto.nome})


@login_required
@requer_empresa
@requer_permissao("estoque", LEITURA)
def detalhe(request, pk):
    produto = get_object_or_404(Produto, pk=pk, empresa=request.empresa)
    return render(request, "estoque/detalhe.html", {
        "produto": produto,
        "saldo": produto.saldo,
        "movimentos": produto.movimentos.select_related("venda")[:200],
        "form": MovimentoForm(),
        "pode_editar": pode(request.membro, "estoque", ESCRITA),
    })


@login_required
@requer_empresa
@requer_permissao("estoque", ESCRITA)
@require_POST
def movimentar(request, pk):
    produto = get_object_or_404(Produto, pk=pk, empresa=request.empresa)
    form = MovimentoForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Revise os dados do movimento: " + "; ".join(
            e for erros in form.errors.values() for e in erros))
        return redirect("estoque:detalhe", pk=produto.pk)
    try:
        services.registrar(
            produto,
            form.cleaned_data["tipo"],
            form.cleaned_data["quantidade"],
            form.cleaned_data["data"],
            form.cleaned_data["motivo"],
            request.user,
        )
        messages.success(request, "Movimento registrado.")
    except ValueError as erro:
        messages.error(request, str(erro))
    return redirect("estoque:detalhe", pk=produto.pk)
