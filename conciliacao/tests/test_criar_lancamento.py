from datetime import date
from decimal import Decimal

from django.urls import reverse

from conciliacao.models import MovimentoBancario
from conciliacao.parsers import parse_ofx
from conciliacao.services import importar_movimentos
from conciliacao.tests.test_conciliacao import OFX_SGML, ConciliacaoBase, User, SENHA
from core.models import Empresa, Membro
from financeiro.models import Categoria, Lancamento


class CriarLancamentoTests(ConciliacaoBase):
    def setUp(self):
        super().setUp()
        self.client.login(username="admin", password=SENHA)
        importar_movimentos(self.conta, self.empresa, parse_ofx(OFX_SGML))
        self.entrada = MovimentoBancario.objects.get(fitid="001")  # +1500,00
        self.saida = MovimentoBancario.objects.get(fitid="002")    # -320,50

    def test_cria_receita_pago_e_concilia(self):
        from cadastros.models import Pessoa
        cliente = Pessoa.objects.create(empresa=self.empresa, nome="Cliente A", tipo="cliente")
        resp = self.client.post(reverse("conciliacao:criar_lancamento", args=[self.entrada.id]),
                                {"descricao": "Pix cliente A", "categoria": self.receita.id,
                                 "pessoa": cliente.id})
        self.assertEqual(resp.status_code, 302)
        self.entrada.refresh_from_db()
        l = self.entrada.lancamento
        self.assertEqual(l.tipo, Categoria.RECEITA)
        self.assertEqual(l.valor, Decimal("1500.00"))
        self.assertEqual(l.situacao, Lancamento.PAGO)
        self.assertEqual(l.data_pagamento, date(2026, 11, 5))
        self.assertEqual(l.conta, self.conta)
        self.assertEqual(l.criado_por, self.admin)
        self.assertEqual(l.pessoa, cliente)
        self.assertEqual(l.favorecido, "Cliente A")

    def test_cria_despesa_com_categoria_de_despesa(self):
        self.client.post(reverse("conciliacao:criar_lancamento", args=[self.saida.id]),
                         {"descricao": "Tarifa", "categoria": self.despesa.id})
        self.saida.refresh_from_db()
        self.assertEqual(self.saida.lancamento.tipo, Categoria.DESPESA)
        self.assertEqual(self.saida.lancamento.valor, Decimal("320.50"))

    def test_categoria_do_tipo_errado_nao_aparece_no_formulario(self):
        resp = self.client.get(reverse("conciliacao:criar_lancamento", args=[self.entrada.id]))
        opcoes = [c for c in resp.context["form"].fields["categoria"].queryset]
        self.assertIn(self.receita, opcoes)
        self.assertNotIn(self.despesa, opcoes)

    def test_nao_duplica_se_ja_conciliado(self):
        self.client.post(reverse("conciliacao:criar_lancamento", args=[self.entrada.id]),
                         {"descricao": "Primeiro"})
        self.client.post(reverse("conciliacao:criar_lancamento", args=[self.entrada.id]),
                         {"descricao": "Segundo"})
        self.assertEqual(Lancamento.objects.filter(descricao__in=["Primeiro", "Segundo"]).count(), 1)

    def test_nao_aceita_movimento_de_outra_empresa(self):
        outra = Empresa.objects.create(nome="Outra")
        User.objects.create_user("intruso", password=SENHA)
        Membro.objects.create(usuario=User.objects.get(username="intruso"), empresa=outra, perfil="administrador")
        self.client.logout()
        self.client.login(username="intruso", password=SENHA)
        resp = self.client.post(reverse("conciliacao:criar_lancamento", args=[self.entrada.id]),
                                {"descricao": "Invasão"})
        self.assertEqual(resp.status_code, 404)
        self.assertFalse(Lancamento.objects.filter(descricao="Invasão").exists())

    def test_perfil_sem_escrita_financeira_e_bloqueado(self):
        Membro.objects.filter(usuario=self.admin).update(perfil="contador")
        resp = self.client.post(reverse("conciliacao:criar_lancamento", args=[self.entrada.id]),
                                {"descricao": "Nao"})
        self.assertEqual(resp.status_code, 403)
