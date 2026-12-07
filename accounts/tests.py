from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class HomePageTests(TestCase):
    def test_home_page_renders(self):
        response = self.client.get(reverse('home'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'home.html')

    def test_stylesheet_is_linked(self):
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'css/site.css')


class UserModelTests(TestCase):
    def test_custom_user_model_is_active(self):
        self.assertEqual(User._meta.label, 'accounts.User')

    def test_regular_user_is_not_librarian(self):
        user = User.objects.create_user('visitor', password='pw-12345-abc')
        self.assertFalse(user.is_librarian)

    def test_staff_in_librarians_group_is_librarian(self):
        user = User.objects.create_user('lib', password='pw-12345-abc', is_staff=True)
        group, _ = Group.objects.get_or_create(name='Librarians')
        user.groups.add(group)
        self.assertTrue(user.is_librarian)

    def test_group_without_staff_is_not_librarian(self):
        user = User.objects.create_user('lib', password='pw-12345-abc')
        group, _ = Group.objects.get_or_create(name='Librarians')
        user.groups.add(group)
        self.assertFalse(user.is_librarian)

    def test_superuser_is_librarian(self):
        user = User.objects.create_superuser('root', password='pw-12345-abc')
        self.assertTrue(user.is_librarian)
