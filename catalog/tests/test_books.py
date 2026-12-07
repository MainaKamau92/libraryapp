from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from accounts.roles import LIBRARIANS_GROUP
from catalog.forms import BookForm
from catalog.models import Book

User = get_user_model()


def make_book(**overrides):
    fields = {
        'isbn': '9780141439518',
        'title': 'Pride and Prejudice',
        'author': 'Jane Austen',
        'description': 'A novel of manners.',
        'publication_year': 1813,
        'copies': 2,
    }
    fields.update(overrides)
    return Book.objects.create(**fields)


def make_librarian(username='librarian'):
    # No password: tests use force_login, and skipping hashing keeps them fast.
    user = User.objects.create_user(username, is_staff=True)
    user.groups.add(Group.objects.get(name=LIBRARIANS_GROUP))
    return user


class BookFormTests(TestCase):
    def form_data(self, **overrides):
        data = {
            'isbn': '978-0-14-143951-8',
            'title': 'Pride and Prejudice',
            'author': 'Jane Austen',
            'description': '',
            'publication_year': '',
            'copies': 1,
        }
        data.update(overrides)
        return data

    def test_hyphenated_isbn13_is_normalised(self):
        form = BookForm(data=self.form_data())
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().isbn, '9780141439518')

    def test_isbn10_is_stored_as_isbn13(self):
        form = BookForm(data=self.form_data(isbn='0-14-143951-3'))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().isbn, '9780141439518')

    def test_invalid_isbn_is_rejected(self):
        form = BookForm(data=self.form_data(isbn='9780141439519'))
        self.assertFalse(form.is_valid())
        self.assertIn('isbn', form.errors)

    def test_duplicate_isbn_is_rejected_even_in_isbn10_form(self):
        make_book()
        form = BookForm(data=self.form_data(isbn='0141439513'))
        self.assertFalse(form.is_valid())
        self.assertIn('isbn', form.errors)

    def test_title_and_author_are_required(self):
        form = BookForm(data=self.form_data(title='', author=''))
        self.assertFalse(form.is_valid())
        self.assertIn('title', form.errors)
        self.assertIn('author', form.errors)

    def test_at_least_one_copy(self):
        form = BookForm(data=self.form_data(copies=0))
        self.assertFalse(form.is_valid())
        self.assertIn('copies', form.errors)

    def test_publication_year_must_be_plausible(self):
        for year in (0, 20255):
            with self.subTest(year=year):
                form = BookForm(data=self.form_data(publication_year=year))
                self.assertFalse(form.is_valid())
                self.assertIn('publication_year', form.errors)

    def test_editing_a_book_keeps_its_isbn_valid(self):
        book = make_book()
        form = BookForm(data=self.form_data(title='Pride & Prejudice'), instance=book)
        self.assertTrue(form.is_valid(), form.errors)


class PublicBookPagesTests(TestCase):
    def setUp(self):
        self.book = make_book()

    def test_anyone_can_see_the_book_list(self):
        response = self.client.get(reverse('catalog:book_list'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Pride and Prejudice')
        self.assertContains(response, '9780141439518')

    def test_anyone_can_see_book_details(self):
        response = self.client.get(self.book.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'A novel of manners.')

    def test_missing_book_is_404(self):
        response = self.client.get(reverse('catalog:book_detail', args=[9999]))
        self.assertEqual(response.status_code, 404)

    def test_list_is_ordered_by_title(self):
        # With setUp's 'Pride and Prejudice', neither id order nor ISBN order
        # is alphabetical, so this fails if the default ordering is lost.
        make_book(isbn='9780306406157', title='Animal Farm', author='George Orwell')
        make_book(isbn='9780000000002', title='Zorba the Greek', author='Nikos Kazantzakis')
        response = self.client.get(reverse('catalog:book_list'))
        titles = [book.title for book in response.context['book_list']]
        self.assertEqual(titles, sorted(titles))

    def test_list_is_paginated(self):
        # objects.create() skips field validation, so placeholder ISBNs are fine here.
        for i in range(25):
            Book.objects.create(isbn=f'979{i:010d}', title=f'Book {i:02d}', author='A')
        response = self.client.get(reverse('catalog:book_list'))
        self.assertTrue(response.context['is_paginated'])
        self.assertEqual(len(response.context['book_list']), 20)

    def test_visitors_do_not_see_librarian_actions(self):
        visitor = User.objects.create_user('visitor')
        self.client.force_login(visitor)
        list_response = self.client.get(reverse('catalog:book_list'))
        self.assertNotContains(list_response, reverse('catalog:book_create'))
        detail_response = self.client.get(self.book.get_absolute_url())
        self.assertNotContains(detail_response, reverse('catalog:book_update', args=[self.book.pk]))
        self.assertNotContains(detail_response, reverse('catalog:book_delete', args=[self.book.pk]))


class BookManagementPermissionTests(TestCase):
    def setUp(self):
        self.book = make_book()
        self.management_urls = [
            reverse('catalog:book_create'),
            reverse('catalog:book_update', args=[self.book.pk]),
            reverse('catalog:book_delete', args=[self.book.pk]),
        ]

    def test_anonymous_users_are_sent_to_login(self):
        for url in self.management_urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertRedirects(response, f"{reverse('login')}?next={url}")

    def test_visitors_are_forbidden(self):
        self.client.force_login(User.objects.create_user('visitor'))
        for url in self.management_urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)
                self.assertEqual(self.client.post(url, {}).status_code, 403)
        self.assertTrue(Book.objects.filter(pk=self.book.pk).exists())

    def test_librarians_group_without_staff_status_is_forbidden(self):
        former = User.objects.create_user('former')
        former.groups.add(Group.objects.get(name=LIBRARIANS_GROUP))
        self.client.force_login(former)
        for url in self.management_urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url, {}).status_code, 403)
        self.assertTrue(Book.objects.filter(pk=self.book.pk).exists())
        detail_response = self.client.get(self.book.get_absolute_url())
        self.assertNotContains(detail_response, reverse('catalog:book_update', args=[self.book.pk]))

    def test_librarian_sees_management_links(self):
        self.client.force_login(make_librarian())
        response = self.client.get(self.book.get_absolute_url())
        self.assertContains(response, reverse('catalog:book_update', args=[self.book.pk]))
        self.assertContains(response, reverse('catalog:book_delete', args=[self.book.pk]))


class LibrarianBookManagementTests(TestCase):
    def setUp(self):
        self.client.force_login(make_librarian())

    def test_librarian_can_add_a_book(self):
        response = self.client.post(reverse('catalog:book_create'), {
            'isbn': '0-14-143951-3',
            'title': 'Pride and Prejudice',
            'author': 'Jane Austen',
            'description': 'A novel of manners.',
            'publication_year': 1813,
            'copies': 2,
        })
        book = Book.objects.get()
        self.assertRedirects(response, book.get_absolute_url())
        self.assertEqual(book.isbn, '9780141439518')

    def test_librarian_can_edit_a_book(self):
        book = make_book()
        response = self.client.post(reverse('catalog:book_update', args=[book.pk]), {
            'isbn': book.isbn,
            'title': 'Pride and Prejudice',
            'author': 'Jane Austen',
            'description': 'Updated description.',
            'publication_year': 1813,
            'copies': 4,
        })
        self.assertRedirects(response, book.get_absolute_url())
        book.refresh_from_db()
        self.assertEqual(book.copies, 4)
        self.assertEqual(book.description, 'Updated description.')

    def test_failed_edit_does_not_echo_rejected_title_in_heading(self):
        book = make_book()
        response = self.client.post(reverse('catalog:book_update', args=[book.pk]), {
            'isbn': book.isbn, 'title': '', 'author': 'Jane Austen', 'copies': 1,
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '>Edit book</h1>')

    def test_librarian_can_delete_a_book(self):
        book = make_book()
        response = self.client.post(reverse('catalog:book_delete', args=[book.pk]))
        self.assertRedirects(response, reverse('catalog:book_list'))
        self.assertFalse(Book.objects.exists())
