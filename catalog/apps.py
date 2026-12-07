from django.apps import AppConfig
from django.db.models.signals import post_migrate


class CatalogConfig(AppConfig):
    name = 'catalog'

    def ready(self):
        from accounts.roles import sync_librarians_group

        # Runs after Django has created this app's permissions.
        post_migrate.connect(
            sync_librarians_group,
            sender=self,
            dispatch_uid='catalog.sync_librarians_group',
        )
