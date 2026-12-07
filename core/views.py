from django.views.generic import TemplateView

from catalog.models import Book


class HomeView(TemplateView):
    template_name = 'home.html'
    recent_count = 6

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['recent_books'] = Book.objects.with_availability().order_by('-created_at', '-pk')[
            : self.recent_count
        ]
        context['book_count'] = Book.objects.count()
        return context
