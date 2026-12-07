from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Count, F, Q
from django.urls import reverse
from django.utils import timezone

from .validators import validate_isbn13


def next_year():
    return timezone.now().year + 1


class BookQuerySet(models.QuerySet):
    def with_availability(self):
        """Annotate ``on_loan`` and ``available`` (copies not currently on loan)."""
        queryset = self.annotate(
            on_loan=Count('loans', filter=Q(loans__returned_at__isnull=True)),
        ).annotate(available=F('copies') - F('on_loan'))
        # Django drops Meta.ordering from GROUP BY queries, so restore it
        # unless the caller has chosen an order or cleared it with order_by().
        if not queryset.query.order_by and queryset.query.default_ordering:
            queryset = queryset.order_by(*self.model._meta.ordering)
        return queryset


class BookManager(models.Manager.from_queryset(BookQuerySet)):
    def get_by_natural_key(self, isbn):
        return self.get(isbn=isbn)


class Book(models.Model):
    isbn = models.CharField(
        'ISBN',
        max_length=13,
        unique=True,
        validators=[validate_isbn13],
        help_text='ISBN-10 or ISBN-13. Stored as ISBN-13.',
    )
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    author = models.CharField(max_length=255)
    publication_year = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(next_year)],
    )
    copies = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        help_text='Number of physical copies the library holds.',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = BookManager()

    class Meta:
        ordering = ['title', 'pk']

    def __str__(self):
        return self.title

    def natural_key(self):
        return (self.isbn,)

    def get_absolute_url(self):
        return reverse('catalog:book_detail', kwargs={'pk': self.pk})

    def copies_on_loan(self):
        return self.loans.filter(returned_at__isnull=True).count()


class LoanQuerySet(models.QuerySet):
    def active(self):
        return self.filter(returned_at__isnull=True)

    def returned(self):
        return self.filter(returned_at__isnull=False)


class Loan(models.Model):
    book = models.ForeignKey(Book, on_delete=models.CASCADE, related_name='loans')
    borrower = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='loans',
    )
    borrowed_at = models.DateTimeField(default=timezone.now)
    due_date = models.DateField()
    returned_at = models.DateTimeField(null=True, blank=True)

    objects = LoanQuerySet.as_manager()

    class Meta:
        ordering = ['-borrowed_at', '-pk']
        constraints = [
            models.UniqueConstraint(
                fields=['book', 'borrower'],
                condition=Q(returned_at__isnull=True),
                name='one_active_loan_per_book_per_borrower',
            ),
        ]

    def __str__(self):
        return f'{self.book} → {self.borrower}'

    @property
    def is_active(self):
        return self.returned_at is None

    @property
    def is_overdue(self):
        return self.is_active and self.due_date < timezone.localdate()
