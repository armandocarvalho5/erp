from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from core.models import Empresa, Membro
from financeiro.models import Categoria, Lancamento

User = get_user_model()


class AbasPagarReceberTests(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nome="JBR")
        self.user = User.objects.create_user("admin", password="senha-forte-123")
        Membro.objects.create(usuario=self.user, empresa=self.empresa, perfil="administrador")
        hoje = date.today()
        Lancamento.objects.create(empresa=self.empresa, descricao="Conta a pagar", tipo=Categoria.DESPESA,
                                  valor=Decimal("10.00"), data=hoje, vencimento=hoje)
        Lancamento.objects.create(empresa=self.empresa, descricao="Conta a receber", tipo=Categoria.RECEITA,
                                  valor=Decimal("20.00"), data=hoje, vencimento=hoje)
        self.client.login(username="admin", password="senha-forte-123")

    def test_aba_a_pagar_mostra_so_despesas(self):
        resp = self.client.get(reverse("financeiro:lancamentos"), {"tipo": "despesa"})
        self.assertContains(resp, "Conta a pagar")
        self.assertNotContains(resp, "Conta a receber")

    def test_aba_a_receber_mostra_so_receitas(self):
        resp = self.client.get(reverse("financeiro:lancamentos"), {"tipo": "receita"})
        self.assertContains(resp, "Conta a receber")
        self.assertNotContains(resp, "Conta a pagar")

    def test_titulo_da_area(self):
        resp = self.client.get(reverse("financeiro:lancamentos"))
        self.assertContains(resp, "Contas a pagar e receber")
