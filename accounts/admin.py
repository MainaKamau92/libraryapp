from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    def get_actions(self, request):
        # Bulk delete would skip the per-user check for books on loan.
        actions = super().get_actions(request)
        actions.pop('delete_selected', None)
        return actions

    def has_delete_permission(self, request, obj=None):
        # Deleting a user also deletes their loans; don't lose track of books
        # they still have.
        if obj is not None and obj.loans.filter(returned_at__isnull=True).exists():
            return False
        return super().has_delete_permission(request, obj)
