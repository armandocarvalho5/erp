from django import forms

from .documentos import validar_documento
from .models import Pessoa


class PessoaForm(forms.ModelForm):
    class Meta:
        model = Pessoa
        fields = ["nome", "tipo", "documento", "email", "telefone", "observacoes", "ativo"]
        labels = {"documento": "CPF / CNPJ", "ativo": "Ativo"}
        widgets = {"observacoes": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, empresa, **kwargs):
        super().__init__(*args, **kwargs)
        self.empresa = empresa
        self.fields["documento"].required = False

    def clean_documento(self):
        try:
            digitos = validar_documento(self.cleaned_data.get("documento", ""))
        except ValueError as erro:
            raise forms.ValidationError(str(erro))
        if digitos:
            duplicado = Pessoa.objects.da_empresa(self.empresa).filter(documento=digitos)
            if self.instance.pk:
                duplicado = duplicado.exclude(pk=self.instance.pk)
            if duplicado.exists():
                raise forms.ValidationError("Já existe um cadastro com este CPF/CNPJ.")
        return digitos
