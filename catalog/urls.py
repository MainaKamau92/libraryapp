from django.urls import path

from . import views

app_name = 'catalog'

urlpatterns = [
    path('books/', views.BookListView.as_view(), name='book_list'),
    path('books/add/', views.BookCreateView.as_view(), name='book_create'),
    path('books/<int:pk>/', views.BookDetailView.as_view(), name='book_detail'),
    path('books/<int:pk>/edit/', views.BookUpdateView.as_view(), name='book_update'),
    path('books/<int:pk>/delete/', views.BookDeleteView.as_view(), name='book_delete'),
    path('books/<int:pk>/borrow/', views.BorrowBookView.as_view(), name='book_borrow'),
    path('loans/', views.LoanListView.as_view(), name='loan_list'),
    path('loans/mine/', views.MyLoansView.as_view(), name='my_loans'),
    path('loans/<int:pk>/return/', views.ReturnLoanView.as_view(), name='loan_return'),
]
