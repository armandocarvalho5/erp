from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cadastros.models import Pessoa
from core.models import Empresa, Membro
from estoque.models import ENTRADA, SAIDA, MovimentoEstoque, Produto
from estoque.services import registrar
from financeiro.models import Categoria, Lancamento
from vendas.models import ItemVenda, Venda

User = get_user_model()
SENHA = "senha-forte-123"


class EstoqueBase(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nome="JBR")
        self.outra = Empresa.objects.create(nome="Outra")
        self.admin = User.objects.create_user("admin", password=SENHA)
        Membro.objects.create(usuario=self.admin, empresa=self.empresa, perfil="administrador")
        self.vendas = User.objects.create_user("vendas", password=SENHA)
        Membro.objects.create(usuario=self.vendas, empresa=self.empresa, perfil="vendas")
        self.cliente = Pessoa.objects.create(empresa=self.empresa, nome="Cliente A", tipo="cliente")
        self.categoria = Categoria.objects.create(empresa=self.empresa, nome="Vendas", tipo="receita")
        self.produto = Produto.objects.create(empresa=self.empresa, nome="Cadeira", preco_venda=Decimal("250"))

    def entrada(self, produto, qtd):
        return registrar(produto, ENTRADA, Decimal(qtd), date(2026, 11, 1))

    def venda_com_item(self, produto=None, qtd="2", unit="100", status=Venda.APROVADO):
        v = Venda.objects.create(empresa=self.empresa, pessoa=self.cliente, data=date(2026, 11, 2), status=status)
        ItemVenda.objects.create(empresa=self.empresa, venda=v, produto=produto, descricao="Item",
                                 quantidade=Decimal(qtd), valor_unitario=Decimal(unit))
        return v


class SaldoTests(EstoqueBase):
    def test_saldo_soma_entradas_e_subtrai_saidas(self):
        self.entrada(self.produto, "10")
        registrar(self.produto, SAIDA, Decimal("4"), date(2026, 11, 3))
        self.assertEqual(self.produto.saldo, Decimal("6"))

    def test_saida_sem_saldo_e_recusada(self):
        self.entrada(self.produto, "2")
        with self.assertRaises(ValueError):
            registrar(self.produto, SAIDA, Decimal("3"), date(2026, 11, 3))
        self.assertEqual(self.produto.saldo, Decimal("2"))

    def test_quantidade_zero_ou_negativa_e_recusada(self):
        with self.assertRaises(ValueError):
            registrar(self.produto, ENTRADA, Decimal("0"), date(2026, 11, 3))

    def test_produto_sem_controle_nao_movimenta(self):
        self.produto.controla_estoque = False
        self.produto.save()
        with self.assertRaises(ValueError):
            registrar(self.produto, ENTRADA, Decimal("1"), date(2026, 11, 3))


class BaixaNaVendaTests(EstoqueBase):
    def setUp(self):
        super().setUp()
        self.entrada(self.produto, "5")
        self.client.login(username="admin", password=SENHA)

    def faturar(self, venda):
        return self.client.post(reverse("vendas:faturar", args=[venda.pk]),
                                {"parcelas": "1", "primeiro_vencimento": "2026-12-10"})

    def test_faturar_da_baixa_no_estoque(self):
        v = self.venda_com_item(produto=self.produto, qtd="2")
        self.faturar(v)
        self.produto.refresh_from_db()
        v.refresh_from_db()
        self.assertEqual(v.status, Venda.FATURADO)
        self.assertEqual(self.produto.saldo, Decimal("3"))
        mov = MovimentoEstoque.objects.get(venda=v)
        self.assertEqual((mov.tipo, mov.quantidade), (SAIDA, Decimal("2")))
        self.assertEqual(mov.motivo, f"Venda #{v.numero}")

    def test_item_sem_produto_nao_movimenta(self):
        v = self.venda_com_item(produto=None, qtd="2")
        self.faturar(v)
        self.assertEqual(self.produto.saldo, Decimal("5"))
        self.assertFalse(MovimentoEstoque.objects.filter(venda=v).exists())

    def test_falta_de_estoque_desfaz_tudo(self):
        v = self.venda_com_item(produto=self.produto, qtd="9")
        self.faturar(v)
        v.refresh_from_db()
        self.assertEqual(v.status, Venda.APROVADO)
        self.assertFalse(Lancamento.objects.filter(venda=v).exists())
        self.assertEqual(self.produto.saldo, Decimal("5"))
        self.assertFalse(MovimentoEstoque.objects.filter(venda=v).exists())

    def _dois_itens(self, qtd_cada):
        v = Venda.objects.create(empresa=self.empresa, pessoa=self.cliente, data=date(2026, 11, 2),
                                 status=Venda.APROVADO)
        for _ in range(2):
            ItemVenda.objects.create(empresa=self.empresa, venda=v, produto=self.produto,
                                     descricao="Cadeira", quantidade=Decimal(qtd_cada), valor_unitario=Decimal("10"))
        return v

    def test_mesmo_produto_em_dois_itens_soma_na_baixa(self):
        # Saldo 5. Dois itens de 2 somam 4: cabe.
        v = self._dois_itens("2")
        self.faturar(v)
        v.refresh_from_db()
        self.assertEqual(v.status, Venda.FATURADO)
        self.assertEqual(self.produto.saldo, Decimal("1"))

    def test_mesmo_produto_em_dois_itens_respeita_o_saldo_total(self):
        # Saldo 5. Dois itens de 3 somam 6: não cabe, mesmo que cada um isolado caiba.
        v = self._dois_itens("3")
        self.faturar(v)
        v.refresh_from_db()
        self.assertEqual(v.status, Venda.APROVADO)
        self.assertEqual(self.produto.saldo, Decimal("5"))


class ItemVendaComProdutoTests(EstoqueBase):
    def setUp(self):
        super().setUp()
        self.client.login(username="admin", password=SENHA)

    def payload(self, produto_id, descricao="", valor=""):
        return {
            "pessoa": self.cliente.id, "data": "2026-11-01", "validade": "", "desconto": "0",
            "observacoes": "",
            "itens-TOTAL_FORMS": "1", "itens-INITIAL_FORMS": "0",
            "itens-MIN_NUM_FORMS": "0", "itens-MAX_NUM_FORMS": "1000",
            "itens-0-produto": str(produto_id) if produto_id else "",
            "itens-0-descricao": descricao,
            "itens-0-quantidade": "2",
            "itens-0-valor_unitario": valor,
        }

    def test_preenche_descricao_e_preco_a_partir_do_produto(self):
        self.client.post(reverse("vendas:nova"), self.payload(self.produto.id))
        item = ItemVenda.objects.get()
        self.assertEqual(item.descricao, "Cadeira")
        self.assertEqual(item.valor_unitario, Decimal("250"))
        self.assertEqual(item.produto, self.produto)

    def test_item_sem_produto_exige_descricao_e_valor(self):
        self.client.post(reverse("vendas:nova"), self.payload(None))
        self.assertFalse(ItemVenda.objects.exists())

    def test_produto_de_outra_empresa_nao_e_aceito(self):
        alheio = Produto.objects.create(empresa=self.outra, nome="Alheio", preco_venda=Decimal("1"))
        self.client.post(reverse("vendas:nova"), self.payload(alheio.id, "X", "10"))
        self.assertFalse(ItemVenda.objects.exists())


class TelasEstoqueTests(EstoqueBase):
    def test_admin_registra_movimento_pela_tela(self):
        self.client.login(username="admin", password=SENHA)
        self.client.post(reverse("estoque:movimentar", args=[self.produto.pk]),
                         {"tipo": "entrada", "quantidade": "1.500,50", "data": "2026-11-05", "motivo": "Compra"})
        self.assertEqual(self.produto.saldo, Decimal("1500.50"))

    def test_vendas_consulta_mas_nao_movimenta(self):
        self.client.login(username="vendas", password=SENHA)
        self.assertEqual(self.client.get(reverse("estoque:lista")).status_code, 200)
        resp = self.client.post(reverse("estoque:movimentar", args=[self.produto.pk]),
                                {"tipo": "entrada", "quantidade": "5", "data": "2026-11-05"})
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(self.produto.saldo, Decimal("0"))

    def test_produto_de_outra_empresa_da_404(self):
        alheio = Produto.objects.create(empresa=self.outra, nome="Alheio")
        self.client.login(username="admin", password=SENHA)
        self.assertEqual(self.client.get(reverse("estoque:detalhe", args=[alheio.pk])).status_code, 404)

    def test_lista_mostra_saldo(self):
        self.entrada(self.produto, "7")
        self.client.login(username="admin", password=SENHA)
        resp = self.client.get(reverse("estoque:lista"))
        self.assertContains(resp, "Cadeira")
        self.assertEqual(resp.context["produtos"][0].saldo_atual, Decimal("7"))
