from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.decorators import requer_empresa, requer_permissao
from core.permissoes import ESCRITA, LEITURA, pode
from financeiro.models import ContaBancaria, Lancamento

from .forms import ImportacaoForm, LancamentoDoMovimentoForm
from .models import MovimentoBancario
from .parsers import ErroDeImportacao, ler_extrato
from .services import (
    candidatos, conciliar, conciliar_automatico, criar_lancamento_do_movimento, desconciliar,
    importar_movimentos,
)

LIMITE_LINHAS = 200


@login_required
@requer_empresa
@requer_permissao("conciliacao", LEITURA)
def painel(request):
    empresa = request.empresa
    contas = ContaBancaria.objects.da_empresa(empresa).filter(ativa=True)
    conta_id = request.GET.get("conta")
    situacao = request.GET.get("situacao", "pendentes")
    conta = contas.filter(pk=conta_id).first() if conta_id else contas.first()

    movimentos = MovimentoBancario.objects.da_empresa(empresa).select_related("lancamento")
    if conta:
        movimentos = movimentos.filter(conta=conta)
    if situacao == "pendentes":
        movimentos = movimentos.filter(lancamento__isnull=True)
    elif situacao == "conciliados":
        movimentos = movimentos.filter(lancamento__isnull=False)
    movimentos = list(movimentos[:LIMITE_LINHAS])

    pode_editar = request.membro.perfil in ("administrador", "financeiro")
    if pode_editar:
        for mov in movimentos:
            if not mov.conciliado:
                mov.sugestoes = list(candidatos(mov)[:10])

    resumo = {
        "pendentes": MovimentoBancario.objects.da_empresa(empresa).filter(
            conta=conta, lancamento__isnull=True).count() if conta else 0,
        "conciliados": MovimentoBancario.objects.da_empresa(empresa).filter(
            conta=conta, lancamento__isnull=False).count() if conta else 0,
    }
    return render(request, "conciliacao/painel.html", {
        "contas": contas,
        "conta": conta,
        "situacao": situacao,
        "movimentos": movimentos,
        "resumo": resumo,
        "pode_editar": pode_editar,
    })


@login_required
@requer_empresa
@requer_permissao("conciliacao", ESCRITA)
def importar(request):
    form = ImportacaoForm(request.POST or None, request.FILES or None, empresa=request.empresa)
    if request.method == "POST" and form.is_valid():
        arquivo = form.cleaned_data["arquivo"]
        try:
            movimentos = ler_extrato(arquivo.name, arquivo.read())
        except ErroDeImportacao as erro:
            messages.error(request, str(erro))
        else:
            novos, ignorados = importar_movimentos(form.cleaned_data["conta"], request.empresa, movimentos)
            automaticos = conciliar_automatico(form.cleaned_data["conta"])
            messages.success(
                request,
                f"{novos} movimentos importados, {ignorados} já existiam. "
                f"{automaticos} conciliados automaticamente.",
            )
            return redirect(f"{reverse('conciliacao:painel')}?conta={form.cleaned_data['conta'].id}")
    return render(request, "conciliacao/importar.html", {"form": form})


@login_required
@requer_empresa
@requer_permissao("conciliacao", ESCRITA)
@require_POST
def conciliar_manual(request, pk):
    movimento = get_object_or_404(MovimentoBancario, pk=pk, empresa=request.empresa)
    lancamento = get_object_or_404(Lancamento, pk=request.POST.get("lancamento"), empresa=request.empresa)
    try:
        conciliar(movimento, lancamento)
        messages.success(request, "Movimento conciliado.")
    except ValueError as erro:
        messages.error(request, str(erro))
    return redirect(f"{reverse('conciliacao:painel')}?conta={movimento.conta_id}")


@login_required
@requer_empresa
@requer_permissao("conciliacao", ESCRITA)
@require_POST
def desconciliar_view(request, pk):
    movimento = get_object_or_404(MovimentoBancario, pk=pk, empresa=request.empresa)
    desconciliar(movimento)
    messages.success(request, "Vínculo removido.")
    return redirect(f"{reverse('conciliacao:painel')}?conta={movimento.conta_id}&situacao=conciliados")


@login_required
@requer_empresa
@requer_permissao("conciliacao", ESCRITA)
@require_POST
def conciliar_auto(request):
    conta = get_object_or_404(ContaBancaria, pk=request.POST.get("conta"), empresa=request.empresa)
    total = conciliar_automatico(conta)
    messages.success(request, f"{total} movimentos conciliados automaticamente.")
    return redirect(f"{reverse('conciliacao:painel')}?conta={conta.id}")


@login_required
@requer_empresa
@requer_permissao("conciliacao", ESCRITA)
def criar_lancamento(request, pk):
    movimento = get_object_or_404(MovimentoBancario, pk=pk, empresa=request.empresa)
    if not pode(request.membro, "financeiro", ESCRITA):
        raise PermissionDenied
    if movimento.conciliado:
        messages.info(request, "Este movimento já está conciliado.")
        return redirect(f"{reverse('conciliacao:painel')}?conta={movimento.conta_id}")

    form = LancamentoDoMovimentoForm(
        request.POST or None,
        empresa=request.empresa,
        tipo=movimento.tipo_esperado,
        initial={"descricao": movimento.descricao},
    )
    if request.method == "POST" and form.is_valid():
        criar_lancamento_do_movimento(
            movimento,
            form.cleaned_data["descricao"],
            form.cleaned_data["categoria"],
            form.cleaned_data["favorecido"],
            request.user,
        )
        messages.success(request, "Lançamento criado e conciliado.")
        return redirect(f"{reverse('conciliacao:painel')}?conta={movimento.conta_id}")

    return render(request, "conciliacao/criar_lancamento.html", {
        "form": form,
        "movimento": movimento,
    })
