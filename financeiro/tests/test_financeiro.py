from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from core.dashboard import indicadores_reais
from core.models import Empresa, Membro
from financeiro.models import Categoria, ContaBancaria, Lancamento

User = get_user_model()
SENHA = "senha-forte-123"


class FinanceiroBase(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nome="JBR")
        self.outra = Empresa.objects.create(nome="Outra")
        self.admin = User.objects.create_user("admin", password=SENHA)
        Membro.objects.create(usuario=self.admin, empresa=self.empresa, perfil="administrador")
        self.vendas = User.objects.create_user("vendas", password=SENHA)
        Membro.objects.create(usuario=self.vendas, empresa=self.empresa, perfil="vendas")
        self.cat_receita = Categoria.objects.create(empresa=self.empresa, nome="Serviços", tipo="receita")
        self.cat_despesa = Categoria.objects.create(empresa=self.empresa, nome="Aluguel", tipo="despesa")
        self.conta = ContaBancaria.objects.create(empresa=self.empresa, nome="Banco X")

    def lancar(self, empresa=None, **kw):
        dados = dict(
            empresa=empresa or self.empresa,
            descricao="Teste",
            tipo="receita",
            valor=Decimal("100.00"),
            data=date(2026, 11, 10),
            vencimento=date(2026, 11, 15),
        )
        dados.update(kw)
        return Lancamento.objects.create(**dados)


class IndicadoresReaisTests(FinanceiroBase):
    def test_soma_por_mes_e_tipo(self):
        self.lancar(valor=Decimal("1000"), data=date(2026, 10, 5))
        self.lancar(valor=Decimal("500"), data=date(2026, 10, 20))
        self.lancar(valor=Decimal("300"), tipo="despesa", data=date(2026, 10, 7))
        self.lancar(valor=Decimal("999"), data=date(2026, 9, 1))  # fora do intervalo
        dados = indicadores_reais(self.empresa, date(2026, 10, 1), date(2026, 11, 30))
        self.assertEqual(dados["rotulos"], ["Out/26", "Nov/26"])
        self.assertEqual(dados["receitas"], [1500.0, 0.0])
        self.assertEqual(dados["despesas"], [300.0, 0.0])
        self.assertTrue(dados["tem_dados"])

    def test_nao_inclui_outras_empresas(self):
        self.lancar(empresa=self.outra, valor=Decimal("7000"), data=date(2026, 11, 3))
        dados = indicadores_reais(self.empresa, date(2026, 11, 1), date(2026, 11, 30))
        self.assertEqual(dados["receitas"], [0.0])
        self.assertFalse(dados["tem_dados"])


class LancamentoFluxoTests(FinanceiroBase):
    def setUp(self):
        super().setUp()
        self.client.login(username="admin", password=SENHA)

    def test_cria_lancamento_pela_tela(self):
        resp = self.client.post(reverse("financeiro:lancamento_novo"), {
            "descricao": "Honorários",
            "tipo": "receita",
            "valor": "1500.00",
            "data": "2026-11-01",
            "vencimento": "2026-11-10",
            "categoria": self.cat_receita.id,
            "conta": "",
            "favorecido": "Cliente A",
        })
        self.assertRedirects(resp, reverse("financeiro:lancamentos"))
        l = Lancamento.objects.get(descricao="Honorários")
        self.assertEqual(l.empresa, self.empresa)
        self.assertEqual(l.valor, Decimal("1500.00"))
        self.assertEqual(l.situacao, Lancamento.ABERTO)

    def test_valor_com_virgula_brasileira_e_aceito(self):
        resp = self.client.post(reverse("financeiro:lancamento_novo"), {
            "descricao": "Virgula", "tipo": "despesa", "valor": "1.500,75",
            "data": "2026-11-01", "vencimento": "2026-11-10", "categoria": self.cat_despesa.id,
        })
        self.assertRedirects(resp, reverse("financeiro:lancamentos"))
        self.assertEqual(Lancamento.objects.get(descricao="Virgula").valor, Decimal("1500.75"))

    def test_categoria_de_outro_tipo_e_rejeitada(self):
        resp = self.client.post(reverse("financeiro:lancamento_novo"), {
            "descricao": "Errado",
            "tipo": "receita",
            "valor": "10",
            "data": "2026-11-01",
            "vencimento": "2026-11-10",
            "categoria": self.cat_despesa.id,
        })
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Lancamento.objects.filter(descricao="Errado").exists())

    def test_baixa_marca_como_pago(self):
        l = self.lancar()
        self.client.post(reverse("financeiro:lancamento_baixar", args=[l.id]),
                         {"data_pagamento": "2026-11-14", "conta": self.conta.id})
        l.refresh_from_db()
        self.assertEqual(l.situacao, Lancamento.PAGO)
        self.assertEqual(l.data_pagamento, date(2026, 11, 14))
        self.assertEqual(l.conta, self.conta)

    def test_nao_baixa_lancamento_de_outra_empresa(self):
        l = self.lancar(empresa=self.outra)
        resp = self.client.post(reverse("financeiro:lancamento_baixar", args=[l.id]),
                                {"data_pagamento": "2026-11-14"})
        self.assertEqual(resp.status_code, 404)
        l.refresh_from_db()
        self.assertEqual(l.situacao, Lancamento.ABERTO)

    def test_lista_mostra_so_a_empresa_ativa(self):
        self.lancar(descricao="Minha conta")
        self.lancar(empresa=self.outra, descricao="Conta alheia")
        resp = self.client.get(reverse("financeiro:lancamentos"), {"periodo": "ano", "ano": 2026})
        self.assertContains(resp, "Minha conta")
        self.assertNotContains(resp, "Conta alheia")

    def test_totais_do_periodo(self):
        self.lancar(valor=Decimal("800"))
        self.lancar(valor=Decimal("300"), tipo="despesa")
        resp = self.client.get(reverse("financeiro:lancamentos"), {"periodo": "ano", "ano": 2026})
        self.assertEqual(resp.context["totais"]["saldo"], Decimal("500"))


class PermissaoFinanceiroTests(FinanceiroBase):
    def test_vendas_nao_acessa_financeiro(self):
        self.client.login(username="vendas", password=SENHA)
        self.assertEqual(self.client.get(reverse("financeiro:lancamentos")).status_code, 403)

    def test_vendas_nao_cria_lancamento(self):
        self.client.login(username="vendas", password=SENHA)
        self.assertEqual(self.client.get(reverse("financeiro:lancamento_novo")).status_code, 403)

    def test_cadastro_de_categoria_bloqueado_para_leitura(self):
        from core.models import Membro as M
        M.objects.filter(usuario=self.vendas).update(perfil="contador")
        self.client.login(username="vendas", password=SENHA)
        self.client.post(reverse("financeiro:categorias"), {"nome": "Nova", "tipo": "despesa"})
        self.assertFalse(Categoria.objects.filter(nome="Nova").exists())
