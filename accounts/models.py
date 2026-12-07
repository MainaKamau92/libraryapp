from django.contrib.auth.models import AbstractUser

from .roles import LIBRARIANS_GROUP


class User(AbstractUser):
    """Project user model.

    Visitors are regular users created through sign-up. Librarians are staff
    users who belong to the "Librarians" group.
    """

    @property
    def is_librarian(self):
        return self.is_superuser or (
            self.is_staff and self.groups.filter(name=LIBRARIANS_GROUP).exists()
        )
