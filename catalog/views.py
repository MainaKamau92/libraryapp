from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.formats import date_format
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
)

from .forms import BookForm
from .mixins import LibrarianRequiredMixin
from .models import Book, Loan
from .search import ranked_books
from .services import LoanError, borrow_book, return_loan


# Lists books on the Books page, reusing Django's built-in ListView for paging and rendering.
class BookListView(ListView):
    """The catalogue, or ranked search results when ``?q=`` is given."""

    # Show twenty books per page.
    paginate_by = 20

    # Decides which books to display for this request.
    def get_queryset(self):
        # Read the ?q= search parameter from the URL, defaulting to empty, and trim spaces.
        self.query = self.request.GET.get('q', '').strip()
        # If the user searched for something,
        if self.query:
            # return the matching books in ranked order.
            return ranked_books(self.query)
        # Otherwise, return the full catalogue with each book's availability count.
        return Book.objects.with_availability()

    # Builds the dictionary of values passed to the template.
    def get_context_data(self, **kwargs):
        # Start with the default context from ListView (the book list and pagination info).
        context = super().get_context_data(**kwargs)
        # Pass the search query to the template so the search box and heading can display it.
        context['query'] = self.query
        # Hand the finished context dictionary back to Django to render the page.
        return context


class BookDetailView(DetailView):
    def get_queryset(self):
        return Book.objects.with_availability()

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        if user.is_authenticated:
            context['my_loan'] = Loan.objects.active().filter(book=self.object, borrower=user).first()
        return context


class BookCreateView(LibrarianRequiredMixin, SuccessMessageMixin, CreateView):
    model = Book
    form_class = BookForm
    permission_required = 'catalog.add_book'
    success_message = '"%(title)s" was added to the catalogue.'


class BookUpdateView(LibrarianRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Book
    form_class = BookForm
    permission_required = 'catalog.change_book'
    success_message = '"%(title)s" was updated.'

    def form_valid(self, form):
        # Re-check copies against loans with the book locked, so a borrow that
        # lands after form validation can't leave more loans than copies.
        with transaction.atomic():
            Book.objects.select_for_update().get(pk=self.object.pk)
            on_loan = self.object.copies_on_loan()
            if form.cleaned_data['copies'] < on_loan:
                form.add_error(
                    'copies',
                    f'{on_loan} copies are on loan, so the library must hold at least {on_loan}.',
                )
                return self.form_invalid(form)
            return super().form_valid(form)


class BookDeleteView(LibrarianRequiredMixin, SuccessMessageMixin, DeleteView):
    model = Book
    permission_required = 'catalog.delete_book'
    success_url = reverse_lazy('catalog:book_list')
    success_message = 'The book was removed from the catalogue.'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['copies_on_loan'] = self.object.copies_on_loan()
        return context

    def form_valid(self, form):
        # Lock the book so a borrow can't slip in between the check and the delete.
        with transaction.atomic():
            Book.objects.select_for_update().get(pk=self.object.pk)
            if self.object.copies_on_loan():
                messages.error(
                    self.request,
                    'This book has copies on loan. Check them in before deleting the book.',
                )
                return redirect(self.object)
            return super().form_valid(form)


class BorrowBookView(LoginRequiredMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        book = get_object_or_404(Book, pk=pk)
        try:
            loan = borrow_book(book, request.user)
        except LoanError as error:
            messages.error(request, str(error))
        else:
            messages.success(
                request,
                f'You borrowed "{book.title}". Please return it by {date_format(loan.due_date, "j F Y")}.',
            )
        return redirect(book)


class ReturnLoanView(LoginRequiredMixin, View):
    http_method_names = ['post']

    def post(self, request, pk):
        loan = get_object_or_404(Loan.objects.select_related('book', 'borrower'), pk=pk)
        try:
            return_loan(loan, request.user)
        except PermissionError:
            raise PermissionDenied
        except LoanError as error:
            messages.error(request, str(error))
        else:
            if loan.borrower_id == request.user.pk:
                messages.success(request, f'You returned "{loan.book.title}".')
            else:
                messages.success(
                    request,
                    f'"{loan.book.title}" was checked in from {loan.borrower.get_username()}.',
                )

        next_url = request.POST.get('next')
        if next_url and url_has_allowed_host_and_scheme(
            next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            return redirect(next_url)
        return redirect('catalog:my_loans')


class MyLoansView(LoginRequiredMixin, TemplateView):
    template_name = 'catalog/my_loans.html'
    history_limit = 20

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        loans = Loan.objects.filter(borrower=self.request.user).select_related('book')
        context['active_loans'] = loans.active().order_by('due_date', 'pk')
        context['past_loans'] = loans.returned().order_by('-returned_at')[: self.history_limit]
        return context


class LoanListView(LibrarianRequiredMixin, ListView):
    """All books currently on loan, soonest due first."""

    permission_required = 'catalog.view_loan'
    template_name = 'catalog/loan_list.html'
    context_object_name = 'loans'
    paginate_by = 50

    def paginate_queryset(self, queryset, page_size):
        # After checking in the only loan on the last page, fall back to the
        # new last page instead of a 404.
        paginator = self.get_paginator(queryset, page_size)
        page = paginator.get_page(self.request.GET.get(self.page_kwarg))
        return paginator, page, page.object_list, page.has_other_pages()

    def get_queryset(self):
        return (
            Loan.objects.active()
            .select_related('book', 'borrower')
            .order_by('due_date', 'pk')
        )
