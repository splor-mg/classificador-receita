"""Página inicial pública e rota de entrada na gestão (``/gestao/``)."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class PublicHomeTests(TestCase):
    def test_anonymous_sees_home_without_maintenance_links(self) -> None:
        response = self.client.get(reverse("index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Classificador de Natureza de Receita")
        self.assertContains(response, f'href="{reverse("gestao")}"')
        self.assertContains(response, "Entrar")
        for label in (
            "Séries",
            "Classificações",
            "Níveis Hierárquicos",
            "Itens de Classificação",
            "Variantes",
            "Versões",
            "Bases Legais e Técnicas",
            "Lista de Abreviações",
        ):
            self.assertContains(response, label)
        self.assertNotContains(
            response, reverse("admin:core_itemclassificacao_changelist")
        )

    def test_staff_sees_maintenance_links_and_logout(self) -> None:
        user = get_user_model().objects.create_user(
            username="mantenedor", password="senha-teste", is_staff=True
        )
        self.client.force_login(user)
        response = self.client.get(reverse("index"))
        self.assertContains(
            response, reverse("admin:core_itemclassificacao_changelist")
        )
        self.assertContains(response, "Área de gestão")
        self.assertContains(response, reverse("admin:logout"))

    def test_authenticated_non_staff_does_not_see_maintenance_links(self) -> None:
        user = get_user_model().objects.create_user(
            username="leitor", password="senha-teste"
        )
        self.client.force_login(user)
        response = self.client.get(reverse("index"))
        self.assertNotContains(
            response, reverse("admin:core_itemclassificacao_changelist")
        )
        self.assertNotContains(response, "Área de gestão")


class GestaoRouteTests(TestCase):
    def test_gestao_redirects_to_admin_index(self) -> None:
        response = self.client.get(reverse("gestao"))
        self.assertRedirects(
            response, reverse("admin:index"), fetch_redirect_response=False
        )
        self.assertEqual(response.status_code, 302)

    def test_gestao_reaches_admin_login_when_anonymous(self) -> None:
        response = self.client.get(reverse("gestao"), follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.redirect_chain[-1][0],
            f'{reverse("admin:login")}?next={reverse("admin:index")}',
        )

    def test_admin_branding_links_to_home(self) -> None:
        user = get_user_model().objects.create_user(
            username="mantenedor", password="senha-teste", is_staff=True
        )
        self.client.force_login(user)
        response = self.client.get(reverse("admin:index"))
        self.assertContains(
            response,
            f'<div id="site-name"><a href="{reverse("index")}">Classificador de Natureza de Receita — MG</a></div>',
        )
