"""URL configuration for the library project."""
from django.contrib import admin
from django.urls import include, path

from core.views import HomeView

urlpatterns = [
    path('', HomeView.as_view(), name='home'),
    path('accounts/', include('accounts.urls')),
    path('', include('catalog.urls')),
    path('admin/', admin.site.urls),
]
