from django.test import TestCase
from django.urls import reverse


class FluxoLoginTests(TestCase):
    def test_cria_conta_sai_e_entra_com_a_mesma_senha(self):
        resp = self.client.post(reverse("cadastro"), {
            "username": "maria", "email": "", "password1": "Senha-forte-2026", "password2": "Senha-forte-2026",
        })
        self.assertRedirects(resp, reverse("empresas_nova"), fetch_redirect_response=False)
        self.client.post(reverse("logout"))
        resp = self.client.post(reverse("login"), {"username": "maria", "password": "Senha-forte-2026"})
        self.assertRedirects(resp, reverse("dashboard"), fetch_redirect_response=False)

    def test_login_com_senha_errada_mostra_erro(self):
        self.client.post(reverse("cadastro"), {
            "username": "joao", "email": "", "password1": "Senha-forte-2026", "password2": "Senha-forte-2026",
        })
        self.client.post(reverse("logout"))
        resp = self.client.post(reverse("login"), {"username": "joao", "password": "outra-senha"})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Por favor, entre com um usuário")

    def test_login_nao_aceita_email_no_lugar_do_usuario(self):
        self.client.post(reverse("cadastro"), {
            "username": "ana", "email": "ana@exemplo.com", "password1": "Senha-forte-2026", "password2": "Senha-forte-2026",
        })
        self.client.post(reverse("logout"))
        resp = self.client.post(reverse("login"), {"username": "ana@exemplo.com", "password": "Senha-forte-2026"})
        self.assertEqual(resp.status_code, 200)
