from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from core.models import Empresa, Membro
from financeiro.models import Categoria, ContaBancaria, Lancamento
from conciliacao.models import MovimentoBancario
from conciliacao.parsers import ErroDeImportacao, ler_extrato, parse_csv, parse_ofx
from conciliacao.services import candidatos, conciliar, conciliar_automatico, importar_movimentos

User = get_user_model()
SENHA = "senha-forte-123"

OFX_SGML = b"""OFXHEADER:100
DATA:OFXSGML
<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><BANKTRANLIST>
<DTSTART>20261101
<DTEND>20261130
<STMTTRN>
<TRNTYPE>CREDIT
<DTPOSTED>20261105120000[-3:BRT]
<TRNAMT>1500.00
<FITID>001
<MEMO>PIX RECEBIDO CLIENTE A
</STMTTRN>
<STMTTRN>
<TRNTYPE>DEBIT
<DTPOSTED>20261110
<TRNAMT>-320.50
<FITID>002
<MEMO>TARIFA BANCARIA
</STMTTRN>
</BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>
"""

OFX_XML = """<?xml version="1.0" encoding="UTF-8"?>
<OFX><BANKTRANLIST><STMTTRN><TRNTYPE>DEBIT</TRNTYPE><DTPOSTED>20261112</DTPOSTED>
<TRNAMT>-99.90</TRNAMT><FITID>X9</FITID><NAME>Assinatura</NAME></STMTTRN></BANKTRANLIST></OFX>""".encode()


class ParsersTests(SimpleTestCase):
    def test_ofx_sgml(self):
        movs = parse_ofx(OFX_SGML)
        self.assertEqual(len(movs), 2)
        self.assertEqual(movs[0]["data"], date(2026, 11, 5))
        self.assertEqual(movs[0]["valor"], Decimal("1500.00"))
        self.assertEqual(movs[1]["valor"], Decimal("-320.50"))
        self.assertEqual(movs[1]["descricao"], "TARIFA BANCARIA")

    def test_ofx_xml_usa_name_quando_nao_ha_memo(self):
        movs = parse_ofx(OFX_XML)
        self.assertEqual(movs[0]["descricao"], "Assinatura")
        self.assertEqual(movs[0]["fitid"], "X9")

    def test_csv_com_virgula_decimal_e_sinal(self):
        csv_txt = "Data;Histórico;Valor\n05/11/2026;Recebimento;\"1.234,56\"\n07/11/2026;Compra;\"-45,00\"\n"
        movs = parse_csv(csv_txt.encode("utf-8"))
        self.assertEqual(movs[0]["valor"], Decimal("1234.56"))
        self.assertEqual(movs[1]["valor"], Decimal("-45.00"))
        self.assertEqual(movs[1]["data"], date(2026, 11, 7))

    def test_csv_com_ponto_decimal_e_iso(self):
        movs = parse_csv(b"date,description,amount\n2026-11-02,Pix,250.10\n")
        self.assertEqual(movs[0]["valor"], Decimal("250.10"))

    def test_arquivo_sem_transacoes_gera_erro(self):
        with self.assertRaises(ErroDeImportacao):
            ler_extrato("extrato.ofx", b"<OFX></OFX>")
        with self.assertRaises(ErroDeImportacao):
            parse_csv(b"foo,bar\n1,2\n")


class ConciliacaoBase(TestCase):
    def setUp(self):
        self.empresa = Empresa.objects.create(nome="JBR")
        self.outra = Empresa.objects.create(nome="Outra")
        self.receita = Categoria.objects.create(empresa=self.empresa, nome="Serv", tipo="receita")
        self.despesa = Categoria.objects.create(empresa=self.empresa, nome="Tarifas", tipo="despesa")
        self.conta = ContaBancaria.objects.create(empresa=self.empresa, nome="Banco X")
        self.admin = User.objects.create_user("admin", password=SENHA)
        Membro.objects.create(usuario=self.admin, empresa=self.empresa, perfil="administrador")

    def lanc(self, **kw):
        dados = dict(empresa=self.empresa, descricao="L", tipo="receita", valor=Decimal("1500.00"),
                     data=date(2026, 11, 5), vencimento=date(2026, 11, 5))
        dados.update(kw)
        return Lancamento.objects.create(**dados)


class ImportacaoTests(ConciliacaoBase):
    def test_importa_e_ignora_duplicados(self):
        movs = parse_ofx(OFX_SGML)
        novos, ignorados = importar_movimentos(self.conta, self.empresa, movs)
        self.assertEqual((novos, ignorados), (2, 0))
        novos, ignorados = importar_movimentos(self.conta, self.empresa, movs)
        self.assertEqual((novos, ignorados), (0, 2))
        self.assertEqual(MovimentoBancario.objects.count(), 2)

    def test_mesmo_movimento_em_outra_conta_nao_e_duplicado(self):
        outra_conta = ContaBancaria.objects.create(empresa=self.empresa, nome="Banco Y")
        movs = parse_ofx(OFX_SGML)
        importar_movimentos(self.conta, self.empresa, movs)
        novos, _ = importar_movimentos(outra_conta, self.empresa, movs)
        self.assertEqual(novos, 2)


class MatchingTests(ConciliacaoBase):
    def importar(self, movs):
        importar_movimentos(self.conta, self.empresa, movs)
        return list(MovimentoBancario.objects.filter(conta=self.conta).order_by("data"))

    def test_candidatos_respeitam_tipo_valor_e_janela(self):
        l_ok = self.lanc(valor=Decimal("1500.00"), vencimento=date(2026, 11, 8))
        self.lanc(valor=Decimal("1500.00"), vencimento=date(2026, 12, 30))  # fora da janela
        self.lanc(valor=Decimal("1500.00"), tipo="despesa", categoria=self.despesa)  # tipo errado
        mov = self.importar([{"data": date(2026, 11, 5), "valor": Decimal("1500.00"),
                              "descricao": "Pix", "fitid": "1"}])[0]
        self.assertEqual(list(candidatos(mov)), [l_ok])

    def test_conciliacao_automatica_com_candidato_unico(self):
        self.lanc(valor=Decimal("1500.00"))
        self.importar(parse_ofx(OFX_SGML))
        self.assertEqual(conciliar_automatico(self.conta), 1)
        recebido = MovimentoBancario.objects.get(fitid="001")
        self.assertTrue(recebido.conciliado)
        self.assertEqual(recebido.lancamento.situacao, Lancamento.PAGO)
        self.assertEqual(recebido.lancamento.data_pagamento, date(2026, 11, 5))

    def test_disputa_nao_concilia_automaticamente(self):
        self.lanc(valor=Decimal("1500.00"))
        self.lanc(valor=Decimal("1500.00"), descricao="Outro")
        self.importar(parse_ofx(OFX_SGML))
        self.assertEqual(conciliar_automatico(self.conta), 0)
        self.assertTrue(all(not m.conciliado for m in MovimentoBancario.objects.all()))

    def test_conciliacao_manual(self):
        l = self.lanc(valor=Decimal("1500.00"))
        self.lanc(valor=Decimal("1500.00"), descricao="Outro")
        mov = self.importar(parse_ofx(OFX_SGML))[0]
        conciliar(mov, l)
        mov.refresh_from_db()
        self.assertEqual(mov.lancamento, l)
        l.refresh_from_db()
        self.assertEqual(l.conta, self.conta)

    def test_nao_concilia_valor_diferente(self):
        l = self.lanc(valor=Decimal("1499.00"))
        mov = self.importar(parse_ofx(OFX_SGML))[0]
        with self.assertRaises(ValueError):
            conciliar(mov, l)

    def test_nao_concilia_lancamento_de_outra_empresa(self):
        l = Lancamento.objects.create(empresa=self.outra, descricao="X", tipo="receita",
                                      valor=Decimal("1500.00"), data=date(2026, 11, 5),
                                      vencimento=date(2026, 11, 5))
        mov = self.importar(parse_ofx(OFX_SGML))[0]
        with self.assertRaises(ValueError):
            conciliar(mov, l)


class TelasConciliacaoTests(ConciliacaoBase):
    def setUp(self):
        super().setUp()
        self.client.login(username="admin", password=SENHA)

    def test_importacao_pela_tela(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        arquivo = SimpleUploadedFile("extrato.ofx", OFX_SGML, content_type="application/x-ofx")
        resp = self.client.post(reverse("conciliacao:importar"),
                                {"conta": self.conta.id, "arquivo": arquivo})
        self.assertRedirects(resp, f"{reverse('conciliacao:painel')}?conta={self.conta.id}",
                             fetch_redirect_response=False)
        self.assertEqual(MovimentoBancario.objects.filter(conta=self.conta).count(), 2)

    def test_arquivo_invalido_nao_grava(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        arquivo = SimpleUploadedFile("extrato.csv", b"nada,aqui\n1,2\n", content_type="text/csv")
        self.client.post(reverse("conciliacao:importar"), {"conta": self.conta.id, "arquivo": arquivo})
        self.assertEqual(MovimentoBancario.objects.count(), 0)

    def test_extensao_nao_suportada_e_recusada(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        arquivo = SimpleUploadedFile("extrato.pdf", b"x", content_type="application/pdf")
        resp = self.client.post(reverse("conciliacao:importar"), {"conta": self.conta.id, "arquivo": arquivo})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(MovimentoBancario.objects.count(), 0)

    def test_vendas_nao_acessa_conciliacao(self):
        vendas = User.objects.create_user("vendas", password=SENHA)
        Membro.objects.create(usuario=vendas, empresa=self.empresa, perfil="vendas")
        self.client.logout()
        self.client.login(username="vendas", password=SENHA)
        self.assertEqual(self.client.get(reverse("conciliacao:painel")).status_code, 403)
