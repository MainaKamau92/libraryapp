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


class SignUpTests(TestCase):
    url = reverse('signup')

    def valid_data(self, **overrides):
        data = {
            'username': 'reader',
            'first_name': 'Ada',
            'last_name': 'Reader',
            'email': 'reader@example.com',
            'password1': 'a-long-unusual-passphrase',
            'password2': 'a-long-unusual-passphrase',
        }
        data.update(overrides)
        return data

    def test_signup_page_renders(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'registration/signup.html')

    def test_signup_creates_regular_user_and_logs_in(self):
        response = self.client.post(self.url, self.valid_data())
        self.assertRedirects(response, reverse('home'))
        user = User.objects.get(username='reader')
        self.assertEqual(user.email, 'reader@example.com')
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.is_librarian)
        self.assertEqual(int(self.client.session['_auth_user_id']), user.pk)

    def test_signup_ignores_attempts_to_become_staff(self):
        self.client.post(self.url, self.valid_data(is_staff='on', is_superuser='on'))
        user = User.objects.get(username='reader')
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_email_is_required(self):
        response = self.client.post(self.url, self.valid_data(email=''))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='reader').exists())

    def test_duplicate_email_is_rejected(self):
        User.objects.create_user('existing', email='Reader@Example.com', password='pw-12345-abc')
        response = self.client.post(self.url, self.valid_data())
        self.assertContains(response, 'An account with this email address already exists.')
        self.assertFalse(User.objects.filter(username='reader').exists())

    def test_mismatched_passwords_are_rejected(self):
        response = self.client.post(self.url, self.valid_data(password2='something-else-entirely'))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username='reader').exists())

    def test_logged_in_user_is_redirected_away(self):
        user = User.objects.create_user('reader', password='pw-12345-abc')
        self.client.force_login(user)
        response = self.client.get(self.url)
        self.assertRedirects(response, reverse('home'))


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('reader', password='a-long-unusual-passphrase')

    def test_login_page_renders(self):
        response = self.client.get(reverse('login'))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'registration/login.html')

    def test_login_with_valid_credentials(self):
        response = self.client.post(
            reverse('login'),
            {'username': 'reader', 'password': 'a-long-unusual-passphrase'},
        )
        self.assertRedirects(response, reverse('home'))
        self.assertEqual(int(self.client.session['_auth_user_id']), self.user.pk)

    def test_login_with_wrong_password(self):
        response = self.client.post(reverse('login'), {'username': 'reader', 'password': 'wrong'})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_logout_requires_post_and_logs_out(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('logout'))
        self.assertRedirects(response, reverse('home'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_nav_shows_login_links_for_anonymous_users(self):
        response = self.client.get(reverse('home'))
        self.assertContains(response, reverse('login'))
        self.assertContains(response, reverse('signup'))

    def test_nav_shows_logout_for_authenticated_users(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('home'))
        self.assertContains(response, 'Log out')
        self.assertNotContains(response, reverse('admin:index'))
