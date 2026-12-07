"""Librarian role.

Librarians are staff users in the "Librarians" group. The group and its
permissions are created (or topped up) after every ``migrate``.
"""
from django.contrib.auth.models import Group, Permission

LIBRARIANS_GROUP = 'Librarians'

LIBRARIAN_PERMISSIONS = [
    'catalog.view_book',
    'catalog.add_book',
    'catalog.change_book',
    'catalog.delete_book',
]


def get_librarian_permissions():
    perms = Permission.objects.none()
    for perm in LIBRARIAN_PERMISSIONS:
        app_label, codename = perm.split('.')
        perms |= Permission.objects.filter(content_type__app_label=app_label, codename=codename)
    return perms


def sync_librarians_group(**kwargs):
    """Ensure the Librarians group exists and has the librarian permissions.

    Permissions are only ever added, so extra permissions granted by hand in
    the admin are kept.
    """
    group, _ = Group.objects.get_or_create(name=LIBRARIANS_GROUP)
    group.permissions.add(*get_librarian_permissions())
    return group
