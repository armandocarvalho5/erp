from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from .models import Empresa, Membro
from .permissoes import PERFIS

User = get_user_model()


class EmpresaForm(forms.ModelForm):
    class Meta:
        model = Empresa
        fields = ["nome", "razao_social", "cnpj"]
        labels = {"nome": "Nome fantasia", "razao_social": "Razão social", "cnpj": "CNPJ"}

    def clean_cnpj(self):
        cnpj = self.cleaned_data.get("cnpj") or None
        if cnpj:
            digitos = "".join(c for c in cnpj if c.isdigit())
            if len(digitos) != 14:
                raise forms.ValidationError("O CNPJ deve ter 14 dígitos.")
            return digitos
        return None


class MembroForm(forms.Form):
    """Adiciona alguém à empresa. Se o usuário não existir, ele é criado com a senha informada."""

    username = forms.CharField(label="Usuário (login)", max_length=150)
    email = forms.EmailField(label="E-mail", required=False)
    perfil = forms.ChoiceField(label="Perfil", choices=list(PERFIS.items()))
    senha_inicial = forms.CharField(
        label="Senha inicial (só para usuário novo)",
        required=False,
        widget=forms.PasswordInput,
        help_text="Deixe em branco se o usuário já existe.",
    )

    def clean(self):
        dados = super().clean()
        username = dados.get("username")
        if username and not User.objects.filter(username=username).exists():
            if not dados.get("senha_inicial"):
                self.add_error("senha_inicial", "Informe uma senha para o novo usuário.")
        return dados

    def salvar(self, empresa):
        dados = self.cleaned_data
        usuario = User.objects.filter(username=dados["username"]).first()
        if usuario is None:
            usuario = User(username=dados["username"], email=dados.get("email", ""))
            usuario.set_password(dados["senha_inicial"])
            usuario.save()
        membro, _ = Membro.objects.update_or_create(
            usuario=usuario,
            empresa=empresa,
            defaults={"perfil": dados["perfil"], "ativo": True},
        )
        return membro


class CadastroForm(UserCreationForm):
    email = forms.EmailField(required=False)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email")
