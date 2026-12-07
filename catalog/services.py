"""Borrowing rules. Views call these instead of creating or updating loans directly."""
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import Book, Loan


class LoanError(Exception):
    """A borrowing or return request that breaks a library rule."""


def borrow_book(book, user):
    """Lend a copy of ``book`` to ``user`` and return the new Loan."""
    with transaction.atomic():
        # Lock the borrower, then the book, so concurrent requests can't break
        # the per-user limit or take the last copy twice. (select_for_update is
        # a no-op on SQLite, which serialises writes anyway.) Always lock in
        # this order to avoid deadlocks.
        get_user_model().objects.select_for_update().get(pk=user.pk)
        book = Book.objects.select_for_update().get(pk=book.pk)

        if Loan.objects.active().filter(book=book, borrower=user).exists():
            raise LoanError('You already have this book on loan.')

        if Loan.objects.active().filter(borrower=user).count() >= settings.LIBRARY_MAX_ACTIVE_LOANS:
            raise LoanError(
                f'You can have at most {settings.LIBRARY_MAX_ACTIVE_LOANS} books on loan at once. '
                'Return one before borrowing another.'
            )

        if book.copies_on_loan() >= book.copies:
            raise LoanError('All copies of this book are on loan right now.')

        due_date = timezone.localdate() + timedelta(days=settings.LIBRARY_LOAN_PERIOD_DAYS)
        try:
            with transaction.atomic():
                return Loan.objects.create(book=book, borrower=user, due_date=due_date)
        except IntegrityError:
            raise LoanError('You already have this book on loan.')


def can_return(loan, user):
    """Borrowers can return their own loans; librarians can check in any loan."""
    if loan.borrower_id == user.pk:
        return True
    return user.is_librarian and user.has_perm('catalog.change_loan')


def return_loan(loan, user):
    if not can_return(loan, user):
        raise PermissionError('You cannot return this loan.')

    with transaction.atomic():
        loan = Loan.objects.select_for_update().get(pk=loan.pk)
        if not loan.is_active:
            raise LoanError('This book has already been returned.')
        loan.returned_at = timezone.now()
        loan.save(update_fields=['returned_at'])
    return loan
