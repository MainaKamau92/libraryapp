from django.contrib.auth.mixins import PermissionRequiredMixin
from django.contrib.messages.views import SuccessMessageMixin
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from .forms import BookForm
from .models import Book


class BookListView(ListView):
    model = Book
    paginate_by = 20


class BookDetailView(DetailView):
    model = Book


class BookCreateView(PermissionRequiredMixin, SuccessMessageMixin, CreateView):
    model = Book
    form_class = BookForm
    permission_required = 'catalog.add_book'
    success_message = '"%(title)s" was added to the catalogue.'


class BookUpdateView(PermissionRequiredMixin, SuccessMessageMixin, UpdateView):
    model = Book
    form_class = BookForm
    permission_required = 'catalog.change_book'
    success_message = '"%(title)s" was updated.'


class BookDeleteView(PermissionRequiredMixin, SuccessMessageMixin, DeleteView):
    model = Book
    permission_required = 'catalog.delete_book'
    success_url = reverse_lazy('catalog:book_list')
    success_message = 'The book was removed from the catalogue.'
