from datetime import date

from django import forms
from django.forms import inlineformset_factory

from cadastros.models import Pessoa
from core.campos import valor_monetario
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
    valor_unitario = valor_monetario(label="Valor unitário (R$)")
    quantidade = forms.DecimalField(max_digits=10, decimal_places=2, min_value=0.01, label="Quantidade")

    class Meta:
        model = ItemVenda
        fields = ["descricao", "quantidade", "valor_unitario"]
        labels = {"descricao": "Descrição"}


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
