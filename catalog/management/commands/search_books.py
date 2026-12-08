from django.core.management.base import BaseCommand, CommandError

from catalog import search
from catalog.models import Book


class Command(BaseCommand):
    help = (
        'Show the ranked search results for a query, with each result\'s tier and score. '
        'Use it to tune the settings at the top of catalog/search.py.'
    )

    def add_arguments(self, parser):
        parser.add_argument('query', help='What to search for: a title (misspelt or not) or an ISBN.')
        parser.add_argument('--limit', type=int, default=10, help='How many results to show (default 10).')

    def handle(self, *args, query, limit, **options):
        if limit < 1:
            raise CommandError('--limit must be 1 or more.')
        self.stdout.write(
            f'Settings: WHOLE_TITLE_WEIGHT={search.WHOLE_TITLE_WEIGHT} '
            f'MIN_SIMILARITY={search.MIN_SIMILARITY} '
            f'IGNORED_WORDS={sorted(search.IGNORED_WORDS)}'
        )
        matches = search.search(query)
        if not matches:
            self.stdout.write(f'No results for "{query}".')
            return

        isbns = dict(Book.objects.filter(pk__in=[m.book_id for m in matches[:limit]]).values_list('pk', 'isbn'))
        self.stdout.write(f'{len(matches)} result(s) for "{query}":')
        for rank, match in enumerate(matches[:limit], start=1):
            self.stdout.write(
                f'{rank:>3}. {search.TIER_NAMES[match.tier]:<13} {match.score:.3f}  '
                f'{match.title}  [{isbns[match.book_id]}]'
            )
        if len(matches) > limit:
            self.stdout.write(f'... and {len(matches) - limit} more (use --limit to see them).')
