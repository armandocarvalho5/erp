from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from cadastros.models import Pessoa
from core.models import Empresa, Membro
from financeiro.models import Categoria, Lancamento
from vendas.models import ItemVenda, Venda
from vendas.services import dividir_em_parcelas, somar_mes

User = get_user_model()
SENHA = "senha-forte-123"


class FuncoesTests(SimpleTestCase):
    def test_parcelas_somam_o_total_sem_perder_centavos(self):
        valores = dividir_em_parcelas(Decimal("100.00"), 3)
        self.assertEqual(valores, [Decimal("33.34"), Decimal("33.33"), Decimal("33.33")])
        self.assertEqual(sum(valores), Decimal("100.00"))

    def test_parcela_unica(self):
        self.assertEqual(dividir_em_parcelas(Decimal("50.00"), 1), [Decimal("50.00")])

    def test_somar_meses_respeita_fim_do_mes(self):
        self.assertEqual(somar_mes(date(2026, 1, 31), 1), date(2026, 2, 28))
        self.assertEqual(somar_mes(date(2026, 11, 15), 2), date(2027, 1, 15))


class VendasBase(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nome="JBR")
        self.outra = Empresa.objects.create(nome="Outra")
        self.cliente = Pessoa.objects.create(empresa=self.empresa, nome="Cliente A", tipo="cliente")
        self.fornecedor = Pessoa.objects.create(empresa=self.empresa, nome="Fornec B", tipo="fornecedor")
        self.categoria = Categoria.objects.create(empresa=self.empresa, nome="Serviços", tipo="receita")
        self.admin = User.objects.create_user("admin", password=SENHA)
        Membro.objects.create(usuario=self.admin, empresa=self.empresa, perfil="administrador")
        self.vendas_user = User.objects.create_user("vendas", password=SENHA)
        Membro.objects.create(usuario=self.vendas_user, empresa=self.empresa, perfil="vendas")

    def criar_venda(self, pessoa=None, itens=((2, "100.00"),), desconto="0", status=Venda.ORCAMENTO, empresa=None):
        venda = Venda.objects.create(
            empresa=empresa or self.empresa,
            pessoa=pessoa or self.cliente,
            data=date(2026, 11, 1),
            desconto=Decimal(desconto),
            status=status,
        )
        for i, (qtd, unit) in enumerate(itens):
            ItemVenda.objects.create(empresa=venda.empresa, venda=venda, descricao=f"Item {i}",
                                     quantidade=Decimal(str(qtd)), valor_unitario=Decimal(unit))
        return venda

    def payload(self, itens, **extra):
        dados = {
            "pessoa": self.cliente.id,
            "data": "2026-11-01",
            "validade": "",
            "desconto": "0",
            "observacoes": "",
            "itens-TOTAL_FORMS": str(len(itens) + 2),
            "itens-INITIAL_FORMS": "0",
            "itens-MIN_NUM_FORMS": "0",
            "itens-MAX_NUM_FORMS": "1000",
        }
        for i, (desc, qtd, unit) in enumerate(itens):
            dados[f"itens-{i}-descricao"] = desc
            dados[f"itens-{i}-quantidade"] = qtd
            dados[f"itens-{i}-valor_unitario"] = unit
        dados.update(extra)
        return dados


class TotaisETipoTests(VendasBase):
    def test_total_com_desconto(self):
        v = self.criar_venda(itens=((2, "100.00"), (1, "50.50")), desconto="30.50")
        self.assertEqual(v.subtotal, Decimal("250.50"))
        self.assertEqual(v.total, Decimal("220.00"))

    def test_numeracao_e_por_empresa(self):
        v1 = self.criar_venda()
        v2 = self.criar_venda()
        outra = self.criar_venda(pessoa=Pessoa.objects.create(empresa=self.outra, nome="X"), empresa=self.outra)
        self.assertEqual((v1.numero, v2.numero, outra.numero), (1, 2, 1))

    def test_pessoa_de_fornecedor_nao_pode_ser_cliente_de_venda(self):
        self.client.login(username="admin", password=SENHA)
        resp = self.client.post(reverse("vendas:nova"), self.payload(
            [("Serviço", "1", "10")], pessoa=self.fornecedor.id))
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Venda.objects.exists())


class CriacaoEdicaoTests(VendasBase):
    def setUp(self):
        super().setUp()
        self.client.login(username="admin", password=SENHA)

    def test_cria_venda_com_itens(self):
        resp = self.client.post(reverse("vendas:nova"), self.payload(
            [("Consultoria", "2", "1.500,00"), ("Relatório", "1", "300")]))
        venda = Venda.objects.get()
        self.assertRedirects(resp, reverse("vendas:detalhe", args=[venda.pk]))
        self.assertEqual(venda.itens.count(), 2)
        self.assertEqual(venda.total, Decimal("3300.00"))
        self.assertEqual(venda.criado_por, self.admin)
        self.assertEqual(venda.status, Venda.ORCAMENTO)

    def test_venda_sem_itens_e_recusada(self):
        self.client.post(reverse("vendas:nova"), self.payload([]))
        self.assertFalse(Venda.objects.exists())

    def test_desconto_maior_que_subtotal_e_recusado(self):
        self.client.post(reverse("vendas:nova"), self.payload([("A", "1", "100")], desconto="150"))
        self.assertFalse(Venda.objects.exists())

    def test_edita_orcamento_e_remove_item(self):
        v = self.criar_venda(itens=((1, "100.00"), (1, "40.00")))
        primeiro = v.itens.order_by("id").first()
        dados = self.payload([("Novo", "3", "10")], desconto="0")
        dados["itens-TOTAL_FORMS"] = "3"
        dados["itens-INITIAL_FORMS"] = "2"
        dados["itens-0-id"] = str(primeiro.id)
        dados["itens-0-venda"] = str(v.id)
        dados["itens-0-descricao"] = primeiro.descricao
        dados["itens-0-quantidade"] = "1"
        dados["itens-0-valor_unitario"] = "100"
        dados["itens-1-id"] = str(v.itens.order_by("id").last().id)
        dados["itens-1-venda"] = str(v.id)
        dados["itens-1-DELETE"] = "on"
        dados["itens-1-descricao"] = "Item 1"
        dados["itens-1-quantidade"] = "1"
        dados["itens-1-valor_unitario"] = "40"
        dados["itens-2-descricao"] = "Novo"
        dados["itens-2-quantidade"] = "3"
        dados["itens-2-valor_unitario"] = "10"
        self.client.post(reverse("vendas:editar", args=[v.pk]), dados)
        v.refresh_from_db()
        self.assertEqual(v.itens.count(), 2)
        self.assertEqual(v.total, Decimal("130.00"))

    def test_nao_edita_venda_aprovada(self):
        v = self.criar_venda(status=Venda.APROVADO)
        resp = self.client.get(reverse("vendas:editar", args=[v.pk]))
        self.assertEqual(resp.status_code, 302)


class FluxoTests(VendasBase):
    def setUp(self):
        super().setUp()
        self.client.login(username="admin", password=SENHA)

    def test_aprovar_depois_faturar_em_parcelas(self):
        v = self.criar_venda(itens=((1, "1000.00"),))
        self.client.post(reverse("vendas:aprovar", args=[v.pk]))
        v.refresh_from_db()
        self.assertEqual(v.status, Venda.APROVADO)

        self.client.post(reverse("vendas:faturar", args=[v.pk]), {
            "parcelas": "3", "primeiro_vencimento": "2026-12-10", "categoria": self.categoria.id,
        })
        v.refresh_from_db()
        self.assertEqual(v.status, Venda.FATURADO)
        cobrancas = list(Lancamento.objects.filter(venda=v).order_by("vencimento"))
        self.assertEqual([c.valor for c in cobrancas], [Decimal("333.34"), Decimal("333.33"), Decimal("333.33")])
        self.assertEqual(sum(c.valor for c in cobrancas), v.total)
        self.assertEqual([c.vencimento for c in cobrancas], [date(2026, 12, 10), date(2027, 1, 10), date(2027, 2, 10)])
        self.assertTrue(all(c.tipo == Categoria.RECEITA and c.pessoa == self.cliente for c in cobrancas))
        self.assertTrue(all(c.situacao == Lancamento.ABERTO for c in cobrancas))
        self.assertEqual(cobrancas[0].descricao, f"Venda #{v.numero} (1/3) - Cliente A")

    def test_nao_fatura_orcamento(self):
        v = self.criar_venda()
        with self.assertRaises(ValueError):
            from vendas.services import faturar
            faturar(v, 1, date(2026, 12, 1), None, self.admin)
        self.assertFalse(Lancamento.objects.filter(venda=v).exists())

    def test_nao_fatura_duas_vezes(self):
        v = self.criar_venda(status=Venda.APROVADO)
        dados = {"parcelas": "1", "primeiro_vencimento": "2026-12-10"}
        self.client.post(reverse("vendas:faturar", args=[v.pk]), dados)
        self.client.post(reverse("vendas:faturar", args=[v.pk]), dados)
        self.assertEqual(Lancamento.objects.filter(venda=v).count(), 1)

    def test_cancelar_orcamento_e_aprovado_mas_nao_faturado(self):
        v = self.criar_venda()
        self.client.post(reverse("vendas:cancelar", args=[v.pk]))
        v.refresh_from_db()
        self.assertEqual(v.status, Venda.CANCELADO)

        f = self.criar_venda(status=Venda.APROVADO)
        self.client.post(reverse("vendas:faturar", args=[f.pk]), {"parcelas": "1", "primeiro_vencimento": "2026-12-10"})
        self.client.post(reverse("vendas:cancelar", args=[f.pk]))
        f.refresh_from_db()
        self.assertEqual(f.status, Venda.FATURADO)

    def test_cobrancas_aparecem_no_financeiro_com_o_nome_do_cliente(self):
        v = self.criar_venda(status=Venda.APROVADO)
        self.client.post(reverse("vendas:faturar", args=[v.pk]), {"parcelas": "1", "primeiro_vencimento": "2026-12-10"})
        resp = self.client.get(reverse("financeiro:lancamentos"), {"periodo": "ano", "ano": 2026})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, f"Venda #{v.numero}")


class PermissoesEIsolamentoTests(VendasBase):
    def test_vendas_cria_mas_nao_fatura(self):
        v = self.criar_venda(status=Venda.APROVADO)
        self.client.login(username="vendas", password=SENHA)
        resp = self.client.post(reverse("vendas:faturar", args=[v.pk]),
                                {"parcelas": "1", "primeiro_vencimento": "2026-12-10"})
        self.assertEqual(resp.status_code, 403)
        self.assertFalse(Lancamento.objects.filter(venda=v).exists())

    def test_contador_so_consulta(self):
        Membro.objects.filter(usuario=self.vendas_user).update(perfil="contador")
        self.client.login(username="vendas", password=SENHA)
        self.assertEqual(self.client.get(reverse("vendas:lista")).status_code, 200)
        self.assertEqual(self.client.get(reverse("vendas:nova")).status_code, 403)

    def test_nao_acessa_venda_de_outra_empresa(self):
        outra_pessoa = Pessoa.objects.create(empresa=self.outra, nome="Alheio", tipo="cliente")
        v = self.criar_venda(pessoa=outra_pessoa, empresa=self.outra)
        self.client.login(username="admin", password=SENHA)
        self.assertEqual(self.client.get(reverse("vendas:detalhe", args=[v.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("vendas:aprovar", args=[v.pk])).status_code, 404)

    def test_lista_so_mostra_a_empresa_ativa(self):
        outra_pessoa = Pessoa.objects.create(empresa=self.outra, nome="Cliente Alheio", tipo="cliente")
        self.criar_venda(pessoa=outra_pessoa, empresa=self.outra)
        self.criar_venda()
        self.client.login(username="admin", password=SENHA)
        resp = self.client.get(reverse("vendas:lista"))
        self.assertContains(resp, "Cliente A")
        self.assertNotContains(resp, "Cliente Alheio")
