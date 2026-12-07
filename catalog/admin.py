from django.contrib import admin

from .forms import BookForm
from .models import Book, Loan


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    form = BookForm
    list_display = ['title', 'author', 'isbn', 'publication_year', 'copies']
    readonly_fields = ['created_at', 'updated_at']


@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    list_display = ['book', 'borrower', 'borrowed_at', 'due_date', 'returned_at']
