from datetime import date

from django import forms
from django.forms import inlineformset_factory

from cadastros.models import Pessoa
from core.campos import valor_monetario
from estoque.models import Produto
from financeiro.models import Categoria

from .models import ItemVenda, Venda


class VendaForm(forms.ModelForm):
    desconto = valor_monetario(label="Desconto (R$)", min_value=None, required=False)

    class Meta:
        model = Venda
        fields = ["pessoa", "data", "validade", "desconto", "observacoes"]
        widgets = {
            "data": forms.DateInput(attrs={"type": "date"}),
            "validade": forms.DateInput(attrs={"type": "date"}),
            "observacoes": forms.Textarea(attrs={"rows": 2}),
        }
        labels = {"pessoa": "Cliente"}

    def __init__(self, *args, empresa, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["pessoa"].queryset = Pessoa.objects.da_empresa(empresa).filter(
            ativo=True, tipo__in=[Pessoa.CLIENTE, Pessoa.AMBOS]
        )
        self.fields["data"].initial = date.today()
        self.fields["validade"].required = False
        self.fields["desconto"].initial = 0


class ItemVendaForm(forms.ModelForm):
    descricao = forms.CharField(max_length=200, required=False, label="Descrição")
    produto = forms.ModelChoiceField(queryset=Produto.objects.none(), required=False, label="Produto (estoque)")
    valor_unitario = valor_monetario(label="Valor unitário (R$)", required=False)
    quantidade = forms.DecimalField(max_digits=10, decimal_places=2, min_value=0.01, label="Quantidade")

    class Meta:
        model = ItemVenda
        fields = ["produto", "descricao", "quantidade", "valor_unitario"]

    def __init__(self, *args, empresa=None, **kwargs):
        super().__init__(*args, **kwargs)
        if empresa is not None:
            self.fields["produto"].queryset = Produto.objects.da_empresa(empresa).filter(ativo=True)

    def clean(self):
        dados = super().clean()
        produto = dados.get("produto")
        if produto:
            if not dados.get("descricao"):
                dados["descricao"] = produto.nome
            if dados.get("valor_unitario") is None:
                if produto.preco_venda is None:
                    self.add_error("valor_unitario", "Informe o valor unitário.")
                else:
                    dados["valor_unitario"] = produto.preco_venda
        else:
            if not dados.get("descricao"):
                self.add_error("descricao", "Informe a descrição ou escolha um produto.")
            if dados.get("valor_unitario") is None:
                self.add_error("valor_unitario", "Informe o valor unitário.")
        return dados


ItemVendaFormSet = inlineformset_factory(
    Venda,
    ItemVenda,
    form=ItemVendaForm,
    extra=5,
    can_delete=True,
    min_num=0,
    validate_min=False,
)


class FaturamentoForm(forms.Form):
    parcelas = forms.IntegerField(min_value=1, max_value=12, initial=1, label="Número de parcelas")
    primeiro_vencimento = forms.DateField(
        label="Vencimento da 1ª parcela",
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    categoria = forms.ModelChoiceField(queryset=Categoria.objects.none(), required=False, label="Categoria")

    def __init__(self, *args, empresa, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["categoria"].queryset = Categoria.objects.da_empresa(empresa).filter(tipo=Categoria.RECEITA)
        self.fields["primeiro_vencimento"].initial = date.today()
