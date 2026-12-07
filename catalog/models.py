from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

from .validators import validate_isbn13


def next_year():
    return timezone.now().year + 1


class BookManager(models.Manager):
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
