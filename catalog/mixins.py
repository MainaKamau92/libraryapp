from django.contrib.auth.mixins import PermissionRequiredMixin


class LibrarianRequiredMixin(PermissionRequiredMixin):
    """Require the librarian role as well as the view's model permission.

    Group membership alone is not enough: a user taken off staff but left in
    the Librarians group loses access, matching ``User.is_librarian``.
    """

    def has_permission(self):
        user = self.request.user
        return user.is_authenticated and user.is_librarian and super().has_permission()
