from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from accounts.roles import sync_librarians_group


class Command(BaseCommand):
    help = 'Give an existing user the librarian role (staff + Librarians group), or remove it.'

    def add_arguments(self, parser):
        parser.add_argument('username')
        parser.add_argument(
            '--remove',
            action='store_true',
            help='Remove the librarian role instead of granting it.',
        )

    def handle(self, *args, username, remove, **options):
        user_model = get_user_model()
        try:
            user = user_model.objects.get(**{user_model.USERNAME_FIELD: username})
        except user_model.DoesNotExist:
            raise CommandError(f'No user named "{username}".')

        group = sync_librarians_group()

        if remove:
            user.groups.remove(group)
            if not user.is_superuser:
                user.is_staff = False
                user.save(update_fields=['is_staff'])
            self.stdout.write(self.style.SUCCESS(f'{username} is no longer a librarian.'))
            return

        user.is_staff = True
        user.save(update_fields=['is_staff'])
        user.groups.add(group)
        self.stdout.write(self.style.SUCCESS(f'{username} is now a librarian.'))
