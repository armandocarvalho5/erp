from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from cadastros.models import Pessoa
from core.models import Empresa, Membro
from financeiro.models import Categoria, Lancamento
from integracao import sincronizacao
from integracao.google_planilhas import ErroPlanilha, extrair_id
from integracao.models import ConexaoPlanilha, LinhaPlanilha
from integracao.sincronizacao import ErroSincronizacao, sincronizar

User = get_user_model()
SENHA = "senha-forte-123"
CABECALHO = ["ID", "Descrição", "Tipo", "Valor", "Data", "Vencimento", "Situação",
             "Data Pagamento", "Categoria", "Cliente/Fornecedor"]


def linha(id_="1", descricao="Mensalidade", tipo="Receita", valor="1.500,00", vencimento="05/12/2026",
          situacao="Em aberto", pagamento="", categoria="Serviços", pessoa="Cliente A"):
    return [id_, descricao, tipo, valor, "01/12/2026", vencimento, situacao, pagamento, categoria, pessoa]


class IntegracaoBase(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nome="JBR")
        self.outra = Empresa.objects.create(nome="Outra")
        self.admin = User.objects.create_user("admin", password=SENHA)
        Membro.objects.create(usuario=self.admin, empresa=self.empresa, perfil="administrador")
        self.vendedor = User.objects.create_user("vendedor", password=SENHA)
        Membro.objects.create(usuario=self.vendedor, empresa=self.empresa, perfil="vendas")
        self.conexao = ConexaoPlanilha.objects.create(
            empresa=self.empresa, nome="Financeiro", spreadsheet_id="abc123", aba="Contas_Pagar_Receber",
        )

    def sync(self, linhas, cabecalho=CABECALHO):
        return sincronizar(self.conexao, cabecalho, linhas)


class SincronizacaoTests(IntegracaoBase):
    def test_cria_lancamento_na_primeira_vez(self):
        resumo = self.sync([linha()])
        self.assertEqual(resumo["criados"], 1)
        l = Lancamento.objects.get(empresa=self.empresa)
        self.assertEqual(l.descricao, "Mensalidade")
        self.assertEqual(l.tipo, Categoria.RECEITA)
        self.assertEqual(l.valor, Decimal("1500.00"))
        self.assertEqual(l.vencimento, date(2026, 12, 5))
        self.assertEqual(l.data, date(2026, 12, 1))
        self.assertEqual(l.situacao, Lancamento.ABERTO)
        self.assertTrue(LinhaPlanilha.objects.filter(conexao=self.conexao, id_externo="1", lancamento=l).exists())

    def test_segunda_sincronizacao_sem_mudanca_nao_duplica(self):
        self.sync([linha()])
        resumo = self.sync([linha()])
        self.assertEqual(resumo["sem_mudanca"], 1)
        self.assertEqual(resumo["criados"], 0)
        self.assertEqual(Lancamento.objects.count(), 1)

    def test_atualiza_quando_valor_muda(self):
        self.sync([linha()])
        resumo = self.sync([linha(valor="1.700,00")])
        self.assertEqual(resumo["atualizados"], 1)
        self.assertEqual(Lancamento.objects.get().valor, Decimal("1700.00"))
        self.assertEqual(Lancamento.objects.count(), 1)

    def test_marcar_como_pago_preenche_data_do_pagamento(self):
        self.sync([linha()])
        self.sync([linha(situacao="Pago", pagamento="10/12/2026")])
        l = Lancamento.objects.get()
        self.assertEqual(l.situacao, Lancamento.PAGO)
        self.assertEqual(l.data_pagamento, date(2026, 12, 10))

    def test_pago_sem_data_usa_vencimento(self):
        self.sync([linha(situacao="Pago")])
        self.assertEqual(Lancamento.objects.get().data_pagamento, date(2026, 12, 5))

    def test_linha_removida_da_planilha_nao_apaga_lancamento(self):
        self.sync([linha("1"), linha("2", descricao="Outra")])
        resumo = self.sync([linha("1")])
        self.assertEqual(resumo["ausentes"], 1)
        self.assertEqual(Lancamento.objects.count(), 2)

    def test_linha_com_erro_nao_aborta_as_demais(self):
        resumo = self.sync([linha("1", valor="abc"), linha("2", descricao="Boa")])
        self.assertEqual(resumo["criados"], 1)
        self.assertEqual(len(resumo["erros"]), 1)
        self.assertIn("Linha 2", resumo["erros"][0])
        self.assertEqual(Lancamento.objects.get().descricao, "Boa")

    def test_linha_com_erro_nao_conta_como_ausente(self):
        self.sync([linha("1")])
        resumo = self.sync([linha("1", tipo="talvez")])
        self.assertEqual(resumo["ausentes"], 0)
        self.assertEqual(len(resumo["erros"]), 1)
        self.assertEqual(Lancamento.objects.get().tipo, Categoria.RECEITA)

    def test_coluna_obrigatoria_faltando_nao_altera_nada(self):
        cabecalho = [c for c in CABECALHO if c != "Valor"]
        with self.assertRaisesMessage(ErroSincronizacao, "valor"):
            self.sync([linha()], cabecalho=cabecalho)
        self.assertEqual(Lancamento.objects.count(), 0)

    def test_linhas_vazias_e_sem_id_sao_ignoradas(self):
        resumo = self.sync([["", "", "", "", "", "", "", "", "", ""], linha(id_="")])
        self.assertEqual(resumo["ignoradas"], 1)
        self.assertEqual(Lancamento.objects.count(), 0)

    def test_cria_categoria_e_pessoa_sem_duplicar(self):
        Categoria.objects.create(empresa=self.empresa, nome="SERVIÇOS", tipo="receita")
        Pessoa.objects.create(empresa=self.empresa, nome="cliente a", tipo="cliente")
        self.sync([linha("1", categoria="Serviços", pessoa="Cliente A"),
                   linha("2", categoria="Consultoria", pessoa="Cliente B")])
        self.assertEqual(Categoria.objects.filter(empresa=self.empresa, tipo="receita").count(), 2)
        self.assertEqual(Pessoa.objects.filter(empresa=self.empresa).count(), 2)
        nova = Pessoa.objects.get(nome="Cliente B")
        self.assertEqual(nova.tipo, Pessoa.CLIENTE)

    def test_despesa_cria_fornecedor(self):
        self.sync([linha("9", tipo="Despesa", pessoa="Fornecedor X", categoria="Aluguel")])
        l = Lancamento.objects.get()
        self.assertEqual(l.tipo, Categoria.DESPESA)
        self.assertEqual(l.pessoa.tipo, Pessoa.FORNECEDOR)

    def test_valor_zero_ou_negativo_e_erro(self):
        resumo = self.sync([linha("1", valor="0"), linha("2", valor="-10")])
        self.assertEqual(len(resumo["erros"]), 2)
        self.assertEqual(Lancamento.objects.count(), 0)


class ExecutarTests(IntegracaoBase):
    def test_executa_com_leitura_mockada_e_guarda_resultado(self):
        with patch("integracao.sincronizacao.ler_aba", return_value=[CABECALHO, linha()]) as ler:
            resultado = sincronizacao.executar(self.conexao)
        ler.assert_called_once_with("abc123", "Contas_Pagar_Receber", "")
        self.assertTrue(resultado["ok"])
        self.conexao.refresh_from_db()
        self.assertIn("1 novos", self.conexao.ultimo_resultado)
        self.assertIsNotNone(self.conexao.ultima_sincronizacao)
        self.assertEqual(self.conexao.ultimo_erro, "")

    def test_erro_de_google_fica_registrado(self):
        with patch("integracao.sincronizacao.ler_aba", side_effect=ErroPlanilha("Sem permissão.")):
            resultado = sincronizacao.executar(self.conexao)
        self.assertFalse(resultado["ok"])
        self.conexao.refresh_from_db()
        self.assertEqual(self.conexao.ultimo_erro, "Sem permissão.")

    def test_aba_vazia_e_erro(self):
        with patch("integracao.sincronizacao.ler_aba", return_value=[]):
            resultado = sincronizacao.executar(self.conexao)
        self.assertFalse(resultado["ok"])

    def test_extrair_id_aceita_link_e_id(self):
        self.assertEqual(
            extrair_id("https://docs.google.com/spreadsheets/d/15qv4L0PGXHf12Wq8yYa9DlO-fqyJZTWysYOjE8Km0pk/edit?usp=sharing"),
            "15qv4L0PGXHf12Wq8yYa9DlO-fqyJZTWysYOjE8Km0pk",
        )
        self.assertEqual(extrair_id(" abc_123 "), "abc_123")


class IsolamentoTests(IntegracaoBase):
    def test_conexao_de_outra_empresa_nao_aparece(self):
        ConexaoPlanilha.objects.create(empresa=self.outra, nome="Outra", spreadsheet_id="zzz")
        self.assertEqual(list(ConexaoPlanilha.objects.da_empresa(self.empresa)), [self.conexao])


@override_settings(INTEGRACAO_TOKEN="segredo-longo")
class ViewsTests(IntegracaoBase):
    def test_cron_recusa_token_errado(self):
        resp = self.client.get(reverse("integracao:cron"), {"token": "errado"})
        self.assertEqual(resp.status_code, 403)

    @patch.dict("os.environ", {"INTEGRACAO_TOKEN": "segredo-longo"})
    def test_cron_sincroniza_planilhas_ativas(self):
        with patch("integracao.sincronizacao.ler_aba", return_value=[CABECALHO, linha()]):
            resp = self.client.get(reverse("integracao:cron"), {"token": "segredo-longo"})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("1 novos", resp.content.decode())
        self.assertEqual(Lancamento.objects.count(), 1)

    def test_sincronizar_agora_exige_login(self):
        resp = self.client.post(reverse("integracao:sincronizar", args=[self.conexao.pk]))
        self.assertEqual(resp.status_code, 302)
        self.assertIn("/entrar/", resp.url)

    def test_vendedor_nao_ve_nem_sincroniza(self):
        self.client.login(username="vendedor", password=SENHA)
        self.assertEqual(self.client.get(reverse("integracao:lista")).status_code, 403)
        resp = self.client.post(reverse("integracao:sincronizar", args=[self.conexao.pk]))
        self.assertEqual(resp.status_code, 403)

    def test_admin_conecta_planilha_pelo_link(self):
        self.client.login(username="admin", password=SENHA)
        resp = self.client.post(reverse("integracao:nova"), {
            "nome": "Nova", "link": "https://docs.google.com/spreadsheets/d/XYZ_987/edit", "aba": "Aba1", "ativa": "on",
        })
        self.assertEqual(resp.status_code, 302)
        nova = ConexaoPlanilha.objects.get(nome="Nova")
        self.assertEqual(nova.spreadsheet_id, "XYZ_987")
        self.assertEqual(nova.empresa, self.empresa)

    def test_admin_sincroniza_agora(self):
        self.client.login(username="admin", password=SENHA)
        with patch("integracao.sincronizacao.ler_aba", return_value=[CABECALHO, linha()]):
            resp = self.client.post(reverse("integracao:sincronizar", args=[self.conexao.pk]), follow=True)
        self.assertContains(resp, "Sincronizado")
        self.assertEqual(Lancamento.objects.count(), 1)


class CredencialTests(TestCase):
    def test_aceita_quebra_de_linha_real_dentro_da_chave(self):
        import json
        from integracao.google_planilhas import ler_aba
        bruto = '{"type": "service_account", "private_key": "-----BEGIN KEY-----\nABC\n-----END KEY-----\n"}'
        # Quebras reais dentro da string (como o painel do Render pode entregar)
        quebrado = bruto.replace("\\n", "\n")
        with patch.dict("os.environ", {"GOOGLE_SERVICE_ACCOUNT_JSON": quebrado}):
            with patch("integracao.google_planilhas.service_account.Credentials.from_service_account_info",
                       side_effect=ValueError("chave de teste")) as fake:
                with self.assertRaises(ErroPlanilha) as ctx:
                    ler_aba("abc", "Aba1")
        self.assertIn("chave de teste", str(ctx.exception))
        info = fake.call_args[0][0]
        self.assertIn("ABC", info["private_key"])


class IntervaloTests(IntegracaoBase):
    def test_monta_intervalo_com_aba(self):
        from integracao.google_planilhas import montar_intervalo
        self.assertEqual(montar_intervalo("Contas_Pagar_Receber", "a11:g"), "Contas_Pagar_Receber!A11:G")
        self.assertEqual(montar_intervalo("Contas_Pagar_Receber", ""), "Contas_Pagar_Receber")

    def test_executar_passa_o_intervalo(self):
        self.conexao.intervalo = "I11:O"
        self.conexao.save()
        with patch("integracao.sincronizacao.ler_aba", return_value=[CABECALHO, linha()]) as ler:
            sincronizacao.executar(self.conexao)
        ler.assert_called_once_with("abc123", "Contas_Pagar_Receber", "I11:O")

    def test_formulario_rejeita_intervalo_invalido(self):
        from integracao.forms import ConexaoForm
        form = ConexaoForm(data={"nome": "X", "link": "abc", "aba": "Aba", "intervalo": "tudo", "ativa": "on"})
        self.assertFalse(form.is_valid())
        self.assertIn("intervalo", form.errors)

    def test_coluna_categoria_obs_e_reconhecida(self):
        cab = ["ID", "Descrição", "Tipo", "Valor", "Vencimento", "Categoria / OBS"]
        resumo = self.sync([["FIX-001", "Coworking", "A Pagar", "99,99", "10/12/2026", "Escritório"]], cabecalho=cab)
        self.assertEqual(resumo["criados"], 1)
        self.assertEqual(Lancamento.objects.get().categoria.nome, "Escritório")
