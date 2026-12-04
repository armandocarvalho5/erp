from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cadastros.models import Pessoa
from core.models import Empresa, Membro
from financeiro.models import Categoria, ContaBancaria, Lancamento
from relatorios import calculos
from vendas.models import ItemVenda, Venda

User = get_user_model()
SENHA = "senha-forte-123"
INI, FIM = date(2026, 11, 1), date(2026, 11, 30)


class RelatoriosBase(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nome="JBR")
        self.outra = Empresa.objects.create(nome="Outra")
        self.serv = Categoria.objects.create(empresa=self.empresa, nome="Serviços", tipo="receita")
        self.aluguel = Categoria.objects.create(empresa=self.empresa, nome="Aluguel", tipo="despesa")
        self.conta = ContaBancaria.objects.create(empresa=self.empresa, nome="Banco", saldo_inicial=Decimal("1000"))
        self.cliente = Pessoa.objects.create(empresa=self.empresa, nome="Cliente A", tipo="cliente")
        self.admin = User.objects.create_user("admin", password=SENHA)
        Membro.objects.create(usuario=self.admin, empresa=self.empresa, perfil="administrador")

    def lanc(self, valor, tipo="receita", categoria=None, data=date(2026, 11, 5), venc=None,
             pago_em=None, empresa=None):
        return Lancamento.objects.create(
            empresa=empresa or self.empresa,
            descricao="L", tipo=tipo, valor=Decimal(valor),
            data=data, vencimento=venc or data,
            categoria=categoria,
            situacao=Lancamento.PAGO if pago_em else Lancamento.ABERTO,
            data_pagamento=pago_em,
        )


class DreTests(RelatoriosBase):
    def test_agrupa_por_categoria_e_calcula_resultado(self):
        self.lanc("1000", categoria=self.serv)
        self.lanc("500", categoria=self.serv)
        self.lanc("200", tipo="despesa", categoria=self.aluguel)
        self.lanc("50", tipo="despesa")  # sem categoria
        d = calculos.dre(self.empresa, INI, FIM)
        self.assertEqual(d["receitas"], [{"nome": "Serviços", "total": Decimal("1500")}])
        self.assertEqual(d["total_despesas"], Decimal("250"))
        self.assertEqual(d["resultado"], Decimal("1250"))
        self.assertEqual(d["margem"], Decimal("83.3"))
        nomes = [x["nome"] for x in d["despesas"]]
        self.assertIn("Sem categoria", nomes)

    def test_competencia_usa_data_do_lancamento_nao_o_pagamento(self):
        # Competência em novembro, pago em dezembro: entra na DRE de novembro.
        self.lanc("300", categoria=self.serv, data=date(2026, 11, 20), pago_em=date(2026, 12, 3))
        self.assertEqual(calculos.dre(self.empresa, INI, FIM)["total_receitas"], Decimal("300"))

    def test_fora_do_periodo_nao_entra(self):
        self.lanc("999", categoria=self.serv, data=date(2026, 10, 31))
        self.assertEqual(calculos.dre(self.empresa, INI, FIM)["total_receitas"], Decimal("0"))

    def test_nao_inclui_outras_empresas(self):
        self.lanc("777", categoria=None, empresa=self.outra)
        self.assertEqual(calculos.dre(self.empresa, INI, FIM)["total_receitas"], Decimal("0"))


class FluxoTests(RelatoriosBase):
    def test_saldo_inicial_considera_contas_e_pagamentos_anteriores(self):
        self.lanc("400", pago_em=date(2026, 10, 15))  # receita antes do período
        self.lanc("100", tipo="despesa", pago_em=date(2026, 10, 20))
        f = calculos.fluxo(self.empresa, INI, FIM)
        self.assertEqual(f["saldo_inicial"], Decimal("1300"))

    def test_realizado_e_previsto_e_saldo_acumulado(self):
        self.lanc("1000", pago_em=date(2026, 11, 10), data=date(2026, 11, 2))         # realizado
        self.lanc("300", tipo="despesa", venc=date(2026, 11, 25), data=date(2026, 11, 2))  # previsto
        f = calculos.fluxo(self.empresa, INI, FIM)
        s = f["series"]
        self.assertEqual(s["entradas_real"], [Decimal("1000")])
        self.assertEqual(s["saidas_prev"], [Decimal("300")])
        # Saldo inicial 1000 + entrada realizada 1000 - saída prevista 300
        self.assertEqual(f["saldos"], [Decimal("1700")])
        self.assertEqual(f["saldo_final"], Decimal("1700"))

    def test_meses_sem_movimento_mantem_o_saldo(self):
        f = calculos.fluxo(self.empresa, date(2026, 10, 1), date(2026, 12, 31))
        self.assertEqual(len(f["meses"]), 3)
        self.assertEqual(f["saldos"], [Decimal("1000")] * 3)


class IndicadoresTests(RelatoriosBase):
    def test_inadimplencia_e_atrasos(self):
        self.lanc("800", venc=date(2026, 11, 1))                      # atrasado em relação a 15/11
        self.lanc("200", venc=date(2026, 11, 30))                     # a vencer
        k = calculos.indicadores(self.empresa, date(2026, 11, 15), INI, FIM)
        self.assertEqual(k["a_receber"], Decimal("1000"))
        self.assertEqual(k["em_atraso"], Decimal("800"))
        self.assertEqual(k["inadimplencia"], Decimal("80.0"))

    def test_ticket_medio_so_de_vendas_faturadas(self):
        for total in ("100", "300"):
            v = Venda.objects.create(empresa=self.empresa, pessoa=self.cliente, data=date(2026, 11, 3),
                                     status=Venda.FATURADO)
            ItemVenda.objects.create(empresa=self.empresa, venda=v, descricao="x",
                                     quantidade=Decimal("1"), valor_unitario=Decimal(total))
        Venda.objects.create(empresa=self.empresa, pessoa=self.cliente, data=date(2026, 11, 3),
                             status=Venda.ORCAMENTO)
        k = calculos.indicadores(self.empresa, date(2026, 11, 15), INI, FIM)
        self.assertEqual(k["qtd_vendas"], 2)
        self.assertEqual(k["faturamento"], Decimal("400"))
        self.assertEqual(k["ticket_medio"], Decimal("200.00"))

    def test_sem_dados_nao_divide_por_zero(self):
        k = calculos.indicadores(self.empresa, date(2026, 11, 15), INI, FIM)
        self.assertIsNone(k["ticket_medio"])
        self.assertEqual(k["inadimplencia"], Decimal("0"))


class TelasRelatoriosTests(RelatoriosBase):
    def setUp(self):
        super().setUp()
        self.client.login(username="admin", password=SENHA)
        self.lanc("1000", categoria=self.serv, pago_em=date(2026, 11, 10))

    def test_painel_renderiza_com_periodo(self):
        resp = self.client.get(reverse("relatorios:painel"), {"periodo": "ano", "ano": 2026})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "DRE por categoria")
        self.assertEqual(resp.context["dre"]["total_receitas"], Decimal("1000"))

    def test_exporta_dre_csv_com_bom_e_separador_brasileiro(self):
        resp = self.client.get(reverse("relatorios:dre_csv"), {"periodo": "mes", "ano": 2026, "mes": 11})
        self.assertEqual(resp.status_code, 200)
        conteudo = resp.content.decode("utf-8")
        self.assertTrue(conteudo.startswith("﻿"))
        self.assertIn("Serviços;1000,00", conteudo)

    def test_exporta_fluxo_csv(self):
        resp = self.client.get(reverse("relatorios:fluxo_csv"), {"periodo": "mes", "ano": 2026, "mes": 11})
        self.assertIn("11/2026;1000,00", resp.content.decode("utf-8"))

    def test_vendas_nao_acessa_relatorios(self):
        vendas = User.objects.create_user("vendas", password=SENHA)
        Membro.objects.create(usuario=vendas, empresa=self.empresa, perfil="vendas")
        self.client.logout()
        self.client.login(username="vendas", password=SENHA)
        self.assertEqual(self.client.get(reverse("relatorios:painel")).status_code, 403)

    def test_contador_consulta(self):
        contador = User.objects.create_user("contador", password=SENHA)
        Membro.objects.create(usuario=contador, empresa=self.empresa, perfil="contador")
        self.client.logout()
        self.client.login(username="contador", password=SENHA)
        self.assertEqual(self.client.get(reverse("relatorios:painel")).status_code, 200)
