from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from cadastros.documentos import validar_cnpj, validar_cpf, validar_documento
from cadastros.models import Pessoa
from core.models import Empresa, Membro
from financeiro.forms import LancamentoForm
from financeiro.models import Categoria, Lancamento

User = get_user_model()
SENHA = "senha-forte-123"


class DocumentosTests(SimpleTestCase):
    def test_cpf_valido(self):
        self.assertTrue(validar_cpf("52998224725"))

    def test_cpf_invalido_por_digito(self):
        self.assertFalse(validar_cpf("52998224724"))

    def test_cpf_com_todos_digitos_iguais(self):
        self.assertFalse(validar_cpf("11111111111"))

    def test_cnpj_valido(self):
        self.assertTrue(validar_cnpj("11222333000181"))

    def test_cnpj_invalido(self):
        self.assertFalse(validar_cnpj("11222333000182"))

    def test_mascara_e_removida(self):
        self.assertEqual(validar_documento("529.982.247-25"), "52998224725")
        self.assertEqual(validar_documento("11.222.333/0001-81"), "11222333000181")

    def test_vazio_e_permitido(self):
        self.assertEqual(validar_documento(""), "")

    def test_tamanho_errado_gera_erro(self):
        with self.assertRaises(ValueError):
            validar_documento("123")


class CadastrosBase(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nome="JBR")
        self.outra = Empresa.objects.create(nome="Outra")
        self.admin = User.objects.create_user("admin", password=SENHA)
        Membro.objects.create(usuario=self.admin, empresa=self.empresa, perfil="administrador")
        self.vendas = User.objects.create_user("vendas", password=SENHA)
        Membro.objects.create(usuario=self.vendas, empresa=self.empresa, perfil="vendas")
        self.contador = User.objects.create_user("contador", password=SENHA)
        Membro.objects.create(usuario=self.contador, empresa=self.empresa, perfil="contador")


class PessoaTests(CadastrosBase):
    def test_cria_cliente_pela_tela(self):
        self.client.login(username="vendas", password=SENHA)
        resp = self.client.post(reverse("cadastros:nova"), {
            "nome": "Maria Silva", "tipo": "cliente", "documento": "529.982.247-25",
            "email": "maria@example.com", "telefone": "", "observacoes": "", "ativo": "on",
        })
        self.assertRedirects(resp, reverse("cadastros:lista"))
        p = Pessoa.objects.get(nome="Maria Silva")
        self.assertEqual(p.documento, "52998224725")
        self.assertEqual(p.empresa, self.empresa)

    def test_documento_duplicado_na_mesma_empresa_e_recusado(self):
        Pessoa.objects.create(empresa=self.empresa, nome="A", documento="52998224725")
        self.client.login(username="vendas", password=SENHA)
        resp = self.client.post(reverse("cadastros:nova"), {
            "nome": "B", "tipo": "cliente", "documento": "52998224725", "ativo": "on",
        })
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Pessoa.objects.filter(nome="B").exists())

    def test_mesmo_documento_em_outra_empresa_e_permitido(self):
        Pessoa.objects.create(empresa=self.outra, nome="A", documento="52998224725")
        self.client.login(username="vendas", password=SENHA)
        self.client.post(reverse("cadastros:nova"), {
            "nome": "B", "tipo": "cliente", "documento": "52998224725", "ativo": "on",
        })
        self.assertTrue(Pessoa.objects.filter(nome="B", empresa=self.empresa).exists())

    def test_lista_isolada_por_empresa_e_busca(self):
        Pessoa.objects.create(empresa=self.empresa, nome="Fornecedor Alfa", tipo="fornecedor")
        Pessoa.objects.create(empresa=self.outra, nome="Alheio Beta")
        self.client.login(username="vendas", password=SENHA)
        resp = self.client.get(reverse("cadastros:lista"), {"q": "alfa"})
        self.assertContains(resp, "Fornecedor Alfa")
        self.assertNotContains(resp, "Alheio")

    def test_inativar_e_reativar(self):
        p = Pessoa.objects.create(empresa=self.empresa, nome="X")
        self.client.login(username="vendas", password=SENHA)
        self.client.post(reverse("cadastros:alternar", args=[p.id]))
        p.refresh_from_db()
        self.assertFalse(p.ativo)

    def test_contador_so_consulta(self):
        self.client.login(username="contador", password=SENHA)
        self.assertEqual(self.client.get(reverse("cadastros:lista")).status_code, 200)
        self.assertEqual(self.client.get(reverse("cadastros:nova")).status_code, 403)

    def test_editar_de_outra_empresa_da_404(self):
        p = Pessoa.objects.create(empresa=self.outra, nome="Alheio")
        self.client.login(username="vendas", password=SENHA)
        self.assertEqual(self.client.get(reverse("cadastros:editar", args=[p.id])).status_code, 404)


class PessoaEmLancamentoTests(CadastrosBase):
    def setUp(self):
        super().setUp()
        self.cliente = Pessoa.objects.create(empresa=self.empresa, nome="Cliente Z", tipo="cliente")
        self.fornecedor = Pessoa.objects.create(empresa=self.empresa, nome="Fornecedor Y", tipo="fornecedor")
        self.ambos = Pessoa.objects.create(empresa=self.empresa, nome="Parceiro", tipo="ambos")
        self.receita = Categoria.objects.create(empresa=self.empresa, nome="Serv", tipo="receita")
        self.despesa = Categoria.objects.create(empresa=self.empresa, nome="Aluguel", tipo="despesa")

    def form(self, tipo, pessoa):
        return LancamentoForm(
            data={"descricao": "X", "tipo": tipo, "valor": "10.00", "data": "2026-11-01",
                  "vencimento": "2026-11-10", "pessoa": pessoa.id},
            empresa=self.empresa,
        )

    def test_cliente_nao_pode_ser_fornecedor_de_despesa(self):
        self.assertFalse(self.form("despesa", self.cliente).is_valid())

    def test_fornecedor_nao_pode_ser_cliente_de_receita(self):
        self.assertFalse(self.form("receita", self.fornecedor).is_valid())

    def test_ambos_servem_para_receita_e_despesa(self):
        self.assertTrue(self.form("receita", self.ambos).is_valid())
        self.assertTrue(self.form("despesa", self.ambos).is_valid())

    def test_nome_fica_gravado_no_lancamento(self):
        l = Lancamento.objects.create(empresa=self.empresa, descricao="Pagto", tipo="receita",
                                      valor=Decimal("10"), data=date(2026, 11, 1),
                                      vencimento=date(2026, 11, 1), pessoa=self.cliente)
        self.assertEqual(l.favorecido, "Cliente Z")
        self.cliente.nome = "Cliente Renomeado"
        self.cliente.save()
        l.refresh_from_db()
        self.assertEqual(l.favorecido, "Cliente Z")
