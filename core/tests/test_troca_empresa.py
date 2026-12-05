from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from cadastros.models import Pessoa
from core.models import Empresa, Membro

User = get_user_model()
SENHA = "senha-forte-2026"


class TrocaEmpresaTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("gestor", password=SENHA)
        self.jbr = Empresa.objects.create(nome="JBR")
        self.doron = Empresa.objects.create(nome="Doron Redes e Telas")
        self.revah = Empresa.objects.create(nome="Revah Redes e Telas")
        Membro.objects.create(usuario=self.user, empresa=self.jbr, perfil="administrador")
        Membro.objects.create(usuario=self.user, empresa=self.doron, perfil="administrador")
        Membro.objects.create(usuario=self.user, empresa=self.revah, perfil="contador")
        self.client.login(username="gestor", password=SENHA)

    def test_seletor_lista_todas_as_empresas_e_a_opcao_de_nova(self):
        resp = self.client.get(reverse("dashboard"))
        self.assertContains(resp, "Doron Redes e Telas")
        self.assertContains(resp, "Revah Redes e Telas")
        self.assertContains(resp, reverse("empresas_nova"))

    def test_troca_entre_empresas_muda_o_contexto(self):
        self.client.post(reverse("empresa_trocar", args=[self.doron.id]))
        self.assertEqual(self.client.get(reverse("dashboard")).context["empresa_atual"], self.doron)
        self.client.post(reverse("empresa_trocar", args=[self.revah.id]))
        resp = self.client.get(reverse("dashboard"))
        self.assertEqual(resp.context["empresa_atual"], self.revah)
        self.assertEqual(resp.context["membro_atual"].perfil, "contador")

    def test_dados_nao_vazam_entre_empresas(self):
        Pessoa.objects.create(empresa=self.jbr, nome="Cliente só da JBR", tipo="cliente")
        self.client.post(reverse("empresa_trocar", args=[self.doron.id]))
        self.assertNotContains(self.client.get(reverse("cadastros:lista")), "Cliente só da JBR")
        self.client.post(reverse("empresa_trocar", args=[self.jbr.id]))
        self.assertContains(self.client.get(reverse("cadastros:lista")), "Cliente só da JBR")

    def test_criar_nova_empresa_torna_o_usuario_administrador_e_ativa(self):
        resp = self.client.post(reverse("empresas_nova"), {"nome": "Terceira Empresa", "razao_social": "", "cnpj": ""})
        self.assertRedirects(resp, reverse("dashboard"), fetch_redirect_response=False)
        nova = Empresa.objects.get(nome="Terceira Empresa")
        self.assertEqual(self.client.get(reverse("dashboard")).context["empresa_atual"], nova)
        self.assertEqual(Membro.objects.get(usuario=self.user, empresa=nova).perfil, "administrador")

    def test_nao_troca_para_empresa_sem_vinculo(self):
        alheia = Empresa.objects.create(nome="Alheia")
        resp = self.client.post(reverse("empresa_trocar", args=[alheia.id]))
        self.assertEqual(resp.status_code, 404)
