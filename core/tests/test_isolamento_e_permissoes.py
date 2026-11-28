from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from core.models import Empresa, Membro
from core.permissoes import ESCRITA, LEITURA, NENHUM, nivel_do_perfil, pode

User = get_user_model()


class PermissoesTests(TestCase):
    def test_administrador_tem_escrita_em_tudo(self):
        self.assertEqual(nivel_do_perfil("administrador", "financeiro"), ESCRITA)
        self.assertEqual(nivel_do_perfil("administrador", "configuracoes"), ESCRITA)

    def test_vendas_nao_ve_financeiro(self):
        self.assertEqual(nivel_do_perfil("vendas", "financeiro"), NENHUM)
        self.assertEqual(nivel_do_perfil("vendas", "vendas"), ESCRITA)

    def test_contador_so_le(self):
        self.assertEqual(nivel_do_perfil("contador", "financeiro"), LEITURA)
        self.assertFalse(pode(Membro(perfil="contador"), "financeiro", ESCRITA))

    def test_perfil_desconhecido_sem_acesso(self):
        self.assertFalse(pode(Membro(perfil="inexistente"), "vendas"))


class IsolamentoTests(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user("ana", password="senha-forte-123")
        self.empresa_a = Empresa.objects.create(nome="Empresa A")
        self.empresa_b = Empresa.objects.create(nome="Empresa B")
        Membro.objects.create(usuario=self.usuario, empresa=self.empresa_a, perfil="administrador")
        self.client.login(username="ana", password="senha-forte-123")

    def test_usuario_nao_acessa_empresa_onde_nao_e_membro(self):
        resp = self.client.post(reverse("empresa_trocar", args=[self.empresa_b.id]))
        self.assertEqual(resp.status_code, 404)

    def test_troca_para_empresa_onde_e_membro(self):
        Membro.objects.create(usuario=self.usuario, empresa=self.empresa_b, perfil="contador")
        self.client.post(reverse("empresa_trocar", args=[self.empresa_b.id]))
        resp = self.client.get(reverse("dashboard"))
        self.assertEqual(resp.context["empresa_atual"], self.empresa_b)
        self.assertEqual(resp.context["membro_atual"].perfil, "contador")

    def test_usuario_sem_empresa_e_redirecionado_para_criar(self):
        sem_empresa = User.objects.create_user("bruno", password="senha-forte-123")
        self.client.login(username="bruno", password="senha-forte-123")
        resp = self.client.get(reverse("dashboard"))
        self.assertRedirects(resp, reverse("empresas_nova"), fetch_redirect_response=False)
        self.assertIsNone(sem_empresa.membros.first())

    def test_nao_administrador_nao_acessa_usuarios(self):
        Membro.objects.filter(usuario=self.usuario).update(perfil="vendas")
        resp = self.client.get(reverse("usuarios"))
        self.assertEqual(resp.status_code, 403)

    def test_administrador_cria_usuario_com_perfil(self):
        resp = self.client.post(
            reverse("usuarios"),
            {"username": "carla", "email": "", "perfil": "financeiro",
             "senha_inicial": "senha-forte-456"},
        )
        self.assertRedirects(resp, reverse("usuarios"))
        carla = User.objects.get(username="carla")
        self.assertTrue(carla.check_password("senha-forte-456"))
        self.assertTrue(Membro.objects.filter(
            usuario=carla, empresa=self.empresa_a, perfil="financeiro").exists())

    def test_cnpj_invalido_e_rejeitado(self):
        resp = self.client.post(reverse("empresas_nova"), {"nome": "X", "cnpj": "123"})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Empresa.objects.filter(nome="X").exists())
