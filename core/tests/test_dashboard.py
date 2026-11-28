from datetime import date

from django.test import SimpleTestCase

from core.dashboard import intervalo, meses_no_intervalo, periodo_anterior, resumir, variacao


class PeriodoTests(SimpleTestCase):
    hoje = date(2026, 11, 28)

    def test_mes_atual(self):
        self.assertEqual(intervalo("mes", self.hoje), (date(2026, 11, 1), date(2026, 11, 30)))

    def test_trimestre_do_mes(self):
        self.assertEqual(
            intervalo("trimestre", self.hoje, mes=5),
            (date(2026, 4, 1), date(2026, 6, 30)),
        )

    def test_ano(self):
        self.assertEqual(intervalo("ano", self.hoje), (date(2026, 1, 1), date(2026, 12, 31)))

    def test_personalizado_invalido_cai_no_mes(self):
        self.assertEqual(
            intervalo("personalizado", self.hoje, inicio=date(2026, 5, 10), fim=date(2026, 5, 1)),
            (date(2026, 11, 1), date(2026, 11, 30)),
        )

    def test_periodo_anterior_mesmo_tamanho(self):
        self.assertEqual(
            periodo_anterior(date(2026, 11, 1), date(2026, 11, 30)),
            (date(2026, 10, 2), date(2026, 10, 31)),
        )

    def test_meses_no_intervalo_atravessa_virada_de_ano(self):
        meses = meses_no_intervalo(date(2026, 11, 1), date(2027, 2, 28))
        self.assertEqual(meses, [(2026, 11), (2026, 12), (2027, 1), (2027, 2)])


class IndicadoresTests(SimpleTestCase):
    def test_resumo_e_margem(self):
        r = resumir({"receitas": [100.0, 300.0], "despesas": [60.0, 140.0]})
        self.assertEqual(r["receita"], 400.0)
        self.assertEqual(r["resultado"], 200.0)
        self.assertEqual(r["margem"], 50.0)

    def test_resumo_sem_receita_nao_divide_por_zero(self):
        self.assertEqual(resumir({"receitas": [0.0], "despesas": [0.0]})["margem"], 0.0)

    def test_variacao_sem_base(self):
        self.assertIsNone(variacao(100, 0))
        self.assertEqual(variacao(150, 100), 50.0)
