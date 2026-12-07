from django.contrib import admin

from .forms import BookForm
from .models import Book


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    form = BookForm
    list_display = ['title', 'author', 'isbn', 'publication_year', 'copies']
    readonly_fields = ['created_at', 'updated_at']
