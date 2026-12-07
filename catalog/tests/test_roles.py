from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import CommandError, call_command
from django.test import TestCase

from accounts.roles import LIBRARIAN_PERMISSIONS, LIBRARIANS_GROUP, sync_librarians_group
from catalog.models import Book
from catalog.validators import is_valid_isbn13

User = get_user_model()


class LibrariansGroupTests(TestCase):
    def test_group_is_created_by_migrate_with_book_permissions(self):
        group = Group.objects.get(name=LIBRARIANS_GROUP)
        codenames = {f'{p.content_type.app_label}.{p.codename}' for p in group.permissions.all()}
        self.assertTrue(set(LIBRARIAN_PERMISSIONS) <= codenames)

    def test_sync_is_idempotent_and_keeps_extra_permissions(self):
        group = Group.objects.get(name=LIBRARIANS_GROUP)
        extra = Permission.objects.get(codename='view_user')
        group.permissions.add(extra)
        sync_librarians_group()
        sync_librarians_group()
        self.assertEqual(Group.objects.filter(name=LIBRARIANS_GROUP).count(), 1)
        self.assertIn(extra, group.permissions.all())


class MakeLibrarianCommandTests(TestCase):
    def test_grants_librarian_role(self):
        user = User.objects.create_user('alice', password='pw-12345-abc')
        call_command('make_librarian', 'alice', stdout=StringIO())
        user = User.objects.get(pk=user.pk)
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_librarian)
        self.assertTrue(user.has_perm('catalog.add_book'))

    def test_removes_librarian_role(self):
        User.objects.create_user('alice', password='pw-12345-abc')
        call_command('make_librarian', 'alice', stdout=StringIO())
        call_command('make_librarian', 'alice', '--remove', stdout=StringIO())
        user = User.objects.get(username='alice')
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_librarian)
        self.assertFalse(user.has_perm('catalog.add_book'))

    def test_remove_keeps_staff_status_granted_for_other_reasons(self):
        user = User.objects.create_user('bob', password='pw-12345-abc')
        user.groups.add(Group.objects.create(name='User managers'))
        call_command('make_librarian', 'bob', stdout=StringIO())
        call_command('make_librarian', 'bob', '--remove', stdout=StringIO())
        user = User.objects.get(pk=user.pk)
        self.assertTrue(user.is_staff)
        self.assertFalse(user.is_librarian)

    def test_unknown_user(self):
        with self.assertRaises(CommandError):
            call_command('make_librarian', 'nobody', stdout=StringIO())


class SampleDataTests(TestCase):
    fixtures = ['sample_books']

    def test_sample_books_load_with_valid_isbns(self):
        self.assertEqual(Book.objects.count(), 500)
        for book in Book.objects.all():
            with self.subTest(book=book.title):
                self.assertTrue(is_valid_isbn13(book.isbn))


    def test_sample_books_include_several_editions_of_the_same_title(self):
        from django.db.models import Count

        repeated = Book.objects.values('title').annotate(n=Count('pk')).filter(n__gt=1)
        self.assertGreater(repeated.count(), 10)


class SampleDataReloadTests(TestCase):
    def test_loading_twice_does_not_duplicate(self):
        call_command('loaddata', 'sample_books', verbosity=0)
        count = Book.objects.count()
        call_command('loaddata', 'sample_books', verbosity=0)
        self.assertEqual(Book.objects.count(), count)

    def test_loading_does_not_overwrite_existing_books(self):
        existing = Book.objects.create(isbn='9780306406157', title='Existing book', author='Someone')
        call_command('loaddata', 'sample_books', verbosity=0)
        existing.refresh_from_db()
        self.assertEqual(existing.title, 'Existing book')
        self.assertEqual(existing.isbn, '9780306406157')
