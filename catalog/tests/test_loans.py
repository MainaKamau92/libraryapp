from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from catalog.forms import BookForm
from catalog.models import Book, Loan
from catalog.services import LoanError, borrow_book, return_loan

from .test_books import make_book, make_librarian

User = get_user_model()


def make_visitor(username='visitor'):
    # No password: tests use force_login, and skipping hashing keeps them fast.
    return User.objects.create_user(username)


class BorrowingRulesTests(TestCase):
    def setUp(self):
        self.book = make_book(copies=1)
        self.visitor = make_visitor()

    @override_settings(LIBRARY_LOAN_PERIOD_DAYS=14)
    def test_borrowing_creates_an_active_loan_due_in_loan_period(self):
        loan = borrow_book(self.book, self.visitor)
        self.assertTrue(loan.is_active)
        self.assertEqual(loan.due_date, timezone.localdate() + timedelta(days=14))

    def test_cannot_borrow_when_no_copies_are_available(self):
        borrow_book(self.book, make_visitor('first'))
        with self.assertRaisesMessage(LoanError, 'All copies'):
            borrow_book(self.book, self.visitor)

    def test_cannot_borrow_the_same_book_twice(self):
        self.book.copies = 3
        self.book.save()
        borrow_book(self.book, self.visitor)
        with self.assertRaisesMessage(LoanError, 'already have this book'):
            borrow_book(self.book, self.visitor)

    @override_settings(LIBRARY_MAX_ACTIVE_LOANS=2)
    def test_cannot_exceed_the_active_loan_limit(self):
        for i in range(2):
            borrow_book(make_book(isbn=f'97803064061{i}0', title=f'Other {i}'), self.visitor)
        with self.assertRaisesMessage(LoanError, 'at most 2'):
            borrow_book(self.book, self.visitor)

    def test_returning_frees_the_copy(self):
        loan = borrow_book(self.book, self.visitor)
        return_loan(loan, self.visitor)
        loan.refresh_from_db()
        self.assertFalse(loan.is_active)
        borrow_book(self.book, make_visitor('next'))

    def test_can_borrow_again_after_returning(self):
        loan = borrow_book(self.book, self.visitor)
        return_loan(loan, self.visitor)
        borrow_book(self.book, self.visitor)
        self.assertEqual(Loan.objects.filter(borrower=self.visitor).count(), 2)

    def test_cannot_return_twice(self):
        loan = borrow_book(self.book, self.visitor)
        return_loan(loan, self.visitor)
        with self.assertRaisesMessage(LoanError, 'already been returned'):
            return_loan(loan, self.visitor)

    def test_cannot_return_someone_elses_loan(self):
        loan = borrow_book(self.book, self.visitor)
        with self.assertRaises(PermissionError):
            return_loan(loan, make_visitor('other'))

    def test_librarian_can_check_in_any_loan(self):
        loan = borrow_book(self.book, self.visitor)
        return_loan(loan, make_librarian())
        loan.refresh_from_db()
        self.assertFalse(loan.is_active)

    def test_overdue(self):
        loan = borrow_book(self.book, self.visitor)
        self.assertFalse(loan.is_overdue)
        loan.due_date = timezone.localdate() - timedelta(days=1)
        self.assertTrue(loan.is_overdue)
        loan.returned_at = timezone.now()
        self.assertFalse(loan.is_overdue)

    def test_availability_keeps_an_explicitly_cleared_ordering(self):
        queryset = Book.objects.order_by().with_availability()
        self.assertFalse(queryset.query.order_by)

    def test_availability_annotation(self):
        self.book.copies = 3
        self.book.save()
        borrow_book(self.book, self.visitor)
        returned = borrow_book(self.book, make_visitor('other'))
        return_loan(returned, returned.borrower)
        book = Book.objects.with_availability().get(pk=self.book.pk)
        self.assertEqual(book.on_loan, 1)
        self.assertEqual(book.available, 2)


class BorrowAndReturnViewTests(TestCase):
    def setUp(self):
        self.book = make_book(copies=1)
        self.visitor = make_visitor()
        self.borrow_url = reverse('catalog:book_borrow', args=[self.book.pk])

    def test_anonymous_users_see_login_prompt_and_cannot_borrow(self):
        response = self.client.get(self.book.get_absolute_url())
        self.assertContains(response, 'to borrow this book')
        response = self.client.post(self.borrow_url)
        self.assertRedirects(response, f"{reverse('login')}?next={self.borrow_url}")
        self.assertFalse(Loan.objects.exists())

    def test_borrow_requires_post(self):
        self.client.force_login(self.visitor)
        self.assertEqual(self.client.get(self.borrow_url).status_code, 405)

    def test_visitor_borrows_from_the_detail_page(self):
        self.client.force_login(self.visitor)
        self.assertContains(self.client.get(self.book.get_absolute_url()), 'Borrow')
        response = self.client.post(self.borrow_url, follow=True)
        self.assertRedirects(response, self.book.get_absolute_url())
        self.assertContains(response, 'You borrowed')
        self.assertContains(response, 'You have this book')
        self.assertContains(response, 'All 1 on loan')

    def test_borrowing_unavailable_book_shows_error(self):
        borrow_book(self.book, make_visitor('first'))
        self.client.force_login(self.visitor)
        response = self.client.post(self.borrow_url, follow=True)
        self.assertContains(response, 'All copies of this book are on loan right now.')
        self.assertFalse(Loan.objects.filter(borrower=self.visitor).exists())

    def test_visitor_returns_from_my_loans(self):
        loan = borrow_book(self.book, self.visitor)
        self.client.force_login(self.visitor)
        self.assertContains(self.client.get(reverse('catalog:my_loans')), self.book.title)
        response = self.client.post(reverse('catalog:loan_return', args=[loan.pk]))
        self.assertRedirects(response, reverse('catalog:my_loans'))
        loan.refresh_from_db()
        self.assertFalse(loan.is_active)

    def test_return_redirects_to_safe_next_url_only(self):
        loan = borrow_book(self.book, self.visitor)
        self.client.force_login(self.visitor)
        response = self.client.post(
            reverse('catalog:loan_return', args=[loan.pk]),
            {'next': 'https://evil.example.com/'},
        )
        self.assertRedirects(response, reverse('catalog:my_loans'))

    def test_visitor_cannot_return_someone_elses_loan(self):
        loan = borrow_book(self.book, make_visitor('owner'))
        self.client.force_login(self.visitor)
        response = self.client.post(reverse('catalog:loan_return', args=[loan.pk]))
        self.assertEqual(response.status_code, 403)
        loan.refresh_from_db()
        self.assertTrue(loan.is_active)

    def test_my_loans_only_shows_own_loans(self):
        borrow_book(self.book, make_visitor('owner'))
        self.client.force_login(self.visitor)
        response = self.client.get(reverse('catalog:my_loans'))
        self.assertEqual(list(response.context['active_loans']), [])

    def test_my_loans_requires_login(self):
        url = reverse('catalog:my_loans')
        self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")


class LibrarianLoanViewTests(TestCase):
    def setUp(self):
        self.book = make_book(copies=2)
        self.visitor = make_visitor()
        self.loan = borrow_book(self.book, self.visitor)
        self.url = reverse('catalog:loan_list')

    def test_visitors_cannot_see_all_loans(self):
        self.client.force_login(self.visitor)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_librarian_sees_active_loans_and_overdue_marker(self):
        Loan.objects.filter(pk=self.loan.pk).update(due_date=timezone.localdate() - timedelta(days=3))
        self.client.force_login(make_librarian())
        response = self.client.get(self.url)
        self.assertContains(response, self.book.title)
        self.assertContains(response, '>Overdue</span>')

    def test_librarian_checks_in_a_loan_and_returns_to_list(self):
        self.client.force_login(make_librarian())
        response = self.client.post(
            reverse('catalog:loan_return', args=[self.loan.pk]),
            {'next': self.url},
        )
        self.assertRedirects(response, self.url)
        self.loan.refresh_from_db()
        self.assertFalse(self.loan.is_active)

    def test_book_with_active_loans_cannot_be_deleted(self):
        self.client.force_login(make_librarian())
        delete_url = reverse('catalog:book_delete', args=[self.book.pk])
        self.assertContains(self.client.get(delete_url), 'on loan')
        response = self.client.post(delete_url)
        self.assertRedirects(response, self.book.get_absolute_url())
        self.assertTrue(Book.objects.filter(pk=self.book.pk).exists())

    def test_book_with_only_returned_loans_can_be_deleted(self):
        return_loan(self.loan, self.visitor)
        self.client.force_login(make_librarian())
        response = self.client.post(reverse('catalog:book_delete', args=[self.book.pk]))
        self.assertRedirects(response, reverse('catalog:book_list'))
        self.assertFalse(Book.objects.filter(pk=self.book.pk).exists())

    def test_copies_cannot_drop_below_copies_on_loan(self):
        borrow_book(self.book, make_visitor('second'))
        form = BookForm(
            data={'isbn': self.book.isbn, 'title': self.book.title, 'author': self.book.author, 'copies': 1},
            instance=self.book,
        )
        self.assertFalse(form.is_valid())
        self.assertIn('copies', form.errors)


class LoanListPaginationTests(TestCase):
    @override_settings(LIBRARY_MAX_ACTIVE_LOANS=100)
    def test_checking_in_last_loan_on_last_page_does_not_404(self):
        book = make_book(copies=60)
        for i in range(51):
            borrow_book(book, make_visitor(f'visitor{i}'))
        last = Loan.objects.active().order_by('-due_date', '-pk').first()
        self.client.force_login(make_librarian())
        url = reverse('catalog:loan_list') + '?page=2'
        response = self.client.post(
            reverse('catalog:loan_return', args=[last.pk]), {'next': url}, follow=True
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['page_obj'].number, 1)


class AdminGuardTests(TestCase):
    def setUp(self):
        self.superuser = User.objects.create_superuser('root', password='pw-12345-abc')
        self.client.force_login(self.superuser)
        self.visitor = make_visitor()
        self.book = make_book(copies=1)
        self.loan = borrow_book(self.book, self.visitor)

    def test_book_with_active_loans_cannot_be_deleted_in_admin(self):
        url = reverse('admin:catalog_book_delete', args=[self.book.pk])
        self.assertEqual(self.client.post(url, {'post': 'yes'}).status_code, 403)
        self.assertTrue(Book.objects.filter(pk=self.book.pk).exists())

    def test_book_bulk_delete_action_is_disabled(self):
        response = self.client.get(reverse('admin:catalog_book_changelist'))
        self.assertNotContains(response, 'delete_selected')

    def test_loans_are_read_only_in_admin(self):
        url = reverse('admin:catalog_loan_change', args=[self.loan.pk])
        self.client.post(url, {'returned_at_0': '', 'due_date': '2000-01-01'})
        self.loan.refresh_from_db()
        self.assertNotEqual(str(self.loan.due_date), '2000-01-01')
        self.assertEqual(self.client.get(reverse('admin:catalog_loan_add')).status_code, 403)

    def test_user_with_active_loans_cannot_be_deleted_in_admin(self):
        url = reverse('admin:accounts_user_delete', args=[self.visitor.pk])
        self.assertEqual(self.client.post(url, {'post': 'yes'}).status_code, 403)
        self.assertTrue(User.objects.filter(pk=self.visitor.pk).exists())

    def test_active_loan_cannot_be_deleted_in_admin(self):
        url = reverse('admin:catalog_loan_delete', args=[self.loan.pk])
        self.assertEqual(self.client.post(url, {'post': 'yes'}).status_code, 403)
        self.assertTrue(Loan.objects.filter(pk=self.loan.pk).exists())

    def test_user_without_active_loans_can_be_deleted_in_admin(self):
        return_loan(self.loan, self.visitor)
        url = reverse('admin:accounts_user_delete', args=[self.visitor.pk])
        self.client.post(url, {'post': 'yes'})
        self.assertFalse(User.objects.filter(pk=self.visitor.pk).exists())


class BookUpdateCopiesTests(TestCase):
    def test_update_view_rejects_copies_below_loans(self):
        book = make_book(copies=2)
        borrow_book(book, make_visitor('a'))
        borrow_book(book, make_visitor('b'))
        self.client.force_login(make_librarian())
        response = self.client.post(reverse('catalog:book_update', args=[book.pk]), {
            'isbn': book.isbn, 'title': book.title, 'author': book.author, 'copies': 1,
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'copies are on loan')
        book.refresh_from_db()
        self.assertEqual(book.copies, 2)
