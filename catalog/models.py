from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse

from .validators import validate_isbn13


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
    publication_year = models.PositiveSmallIntegerField(null=True, blank=True)
    copies = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        help_text='Number of physical copies the library holds.',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['title', 'pk']

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('catalog:book_detail', kwargs={'pk': self.pk})
