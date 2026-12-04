from django import forms

from cadastros.models import Pessoa
from core.campos import valor_monetario

from .models import Categoria, ContaBancaria, Lancamento


class LancamentoForm(forms.ModelForm):
    valor = valor_monetario(label="Valor (R$)")

    class Meta:
        model = Lancamento
        fields = ["descricao", "tipo", "valor", "data", "vencimento", "categoria", "conta", "pessoa"]
        widgets = {
            "data": forms.DateInput(attrs={"type": "date"}),
            "vencimento": forms.DateInput(attrs={"type": "date"}),
        }
        labels = {"data": "Data de competência", "pessoa": "Cliente / fornecedor"}

    def __init__(self, *args, empresa, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["categoria"].queryset = Categoria.objects.da_empresa(empresa)
        self.fields["conta"].queryset = ContaBancaria.objects.da_empresa(empresa).filter(ativa=True)
        self.fields["pessoa"].queryset = Pessoa.objects.da_empresa(empresa).filter(ativo=True)
        self.fields["categoria"].required = False
        self.fields["conta"].required = False
        self.fields["pessoa"].required = False

    def clean(self):
        dados = super().clean()
        categoria = dados.get("categoria")
        tipo = dados.get("tipo")
        pessoa = dados.get("pessoa")
        if categoria and tipo and categoria.tipo != tipo:
            self.add_error("categoria", "A categoria não corresponde ao tipo do lançamento.")
        if pessoa and tipo:
            if tipo == "receita" and not pessoa.aceita_receita:
                self.add_error("pessoa", f"{pessoa.nome} não está cadastrado como cliente.")
            if tipo == "despesa" and not pessoa.aceita_despesa:
                self.add_error("pessoa", f"{pessoa.nome} não está cadastrado como fornecedor.")
        return dados


class BaixaForm(forms.Form):
    data_pagamento = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}), label="Data do pagamento")
    conta = forms.ModelChoiceField(queryset=ContaBancaria.objects.none(), required=False, label="Conta")

    def __init__(self, *args, empresa, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["conta"].queryset = ContaBancaria.objects.da_empresa(empresa).filter(ativa=True)


class CategoriaForm(forms.ModelForm):
    class Meta:
        model = Categoria
        fields = ["nome", "tipo"]
        labels = {"nome": "Nome"}


class ContaBancariaForm(forms.ModelForm):
    saldo_inicial = valor_monetario(label="Saldo inicial (R$)", min_value=None, required=False)

    class Meta:
        model = ContaBancaria
        fields = ["nome", "saldo_inicial"]
        labels = {"nome": "Nome da conta", "saldo_inicial": "Saldo inicial (R$)"}
