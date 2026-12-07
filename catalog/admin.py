from django.contrib import admin

from .forms import BookForm
from .models import Book, Loan


@admin.register(Book)
class BookAdmin(admin.ModelAdmin):
    form = BookForm
    list_display = ['title', 'author', 'isbn', 'publication_year', 'copies']
    readonly_fields = ['created_at', 'updated_at']

    def get_actions(self, request):
        # Bulk delete would skip the per-book check for copies on loan.
        actions = super().get_actions(request)
        actions.pop('delete_selected', None)
        return actions

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.copies_on_loan():
            return False
        return super().has_delete_permission(request, obj)


@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    """Read-only record of loans.

    Loans are created and checked in through the library pages so the
    borrowing rules always apply. Returned loans can be deleted (directly or
    when their book or borrower is deleted); active loans cannot.
    """

    list_display = ['book', 'borrower', 'borrowed_at', 'due_date', 'returned_at']
    list_select_related = ['book', 'borrower']

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop('delete_selected', None)
        return actions

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.is_active:
            return False
        return super().has_delete_permission(request, obj)
