from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from catalog.forms import BookForm
from catalog.tests.test_books import make_book

User = get_user_model()


class HomePageTests(TestCase):
    def test_shows_recently_added_books(self):
        make_book()
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'Recently added')
        self.assertContains(response, 'Pride and Prejudice')
        self.assertContains(response, '2 of 2 available')

    def test_empty_catalogue(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Recently added')

    def test_anonymous_users_get_a_single_sign_up_link(self):
        # The header's Sign up button is the only one; the page doesn't repeat it.
        response = self.client.get(reverse('home'))
        self.assertContains(response, f'href="{reverse("signup")}"', count=1)

    def test_signed_in_users_get_my_loans_link(self):
        self.client.force_login(User.objects.create_user('reader'))
        response = self.client.get(reverse('home'))
        self.assertContains(response, reverse('catalog:my_loans'))
        self.assertNotContains(response, f'href="{reverse("signup")}"')


class FormRenderingTests(TestCase):
    def test_labels_have_no_colon_and_optional_fields_are_marked(self):
        html = BookForm().as_div()
        self.assertIn('>Title</label>', html)
        self.assertNotIn('Title:', html)
        self.assertInHTML(
            '<label for="id_description">Description <span class="font-normal text-zinc-400">optional</span></label>',
            html,
        )

    def test_help_text_comes_after_the_input(self):
        html = BookForm().as_div()
        self.assertLess(html.index('id="id_isbn"'), html.index('id="id_isbn_helptext"'))


class ErrorPageTests(TestCase):
    def test_404_page_uses_site_layout(self):
        with self.settings(DEBUG=False):
            response = self.client.get('/no-such-page/')
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, 'Page not found', status_code=404)
        self.assertContains(response, 'css/site.css', status_code=404)
