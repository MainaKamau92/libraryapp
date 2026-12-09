# BaseCommand is what every manage.py command builds on; CommandError reports a usage mistake cleanly.
from django.core.management.base import BaseCommand, CommandError

# The search module, so we can run the search and read its current settings.
from catalog import search
# The Book model, used to look up each result's ISBN.
from catalog.models import Book


# Django finds this class by its name, Command; the file name becomes the command name, search_books.
class Command(BaseCommand):
    # The description shown by "python manage.py help search_books".
    help = (
        # First half of the description: what the command shows.
        'Show the ranked search results for a query, with each result\'s tier and score. '
        # Second half: what it's for.
        'Use it to tune the settings at the top of catalog/search.py.'
    )

    # Declares the command-line options the command accepts.
    def add_arguments(self, parser):
        # The one required argument: the text to search for.
        parser.add_argument('query', help='What to search for: a title (misspelt or not) or an ISBN.')
        # An optional whole number: how many results to print, ten unless told otherwise.
        parser.add_argument('--limit', type=int, default=10, help='How many results to show (default 10).')

    # Runs when the command is called; the query and limit arrive as keyword arguments.
    def handle(self, *args, query, limit, **options):
        # A limit of zero or less makes no sense,
        if limit < 1:
            # so stop with a clear error message instead.
            raise CommandError('--limit must be 1 or more.')
        # Print the current tuning settings first, so every run records what produced it.
        self.stdout.write(
            # The whole-title weight.
            f'Settings: WHOLE_TITLE_WEIGHT={search.WHOLE_TITLE_WEIGHT} '
            # The similarity cutoff.
            f'MIN_SIMILARITY={search.MIN_SIMILARITY} '
            # The ignored words, sorted so the output is the same every time.
            f'IGNORED_WORDS={sorted(search.IGNORED_WORDS)}'
        )
        # Run the same search the Books page uses.
        matches = search.search(query)
        # If nothing matched,
        if not matches:
            # say so,
            self.stdout.write(f'No results for "{query}".')
            # and stop there.
            return

        # Look up the ISBNs for just the results we'll print, in one database query, as id-to-ISBN pairs.
        isbns = dict(Book.objects.filter(pk__in=[m.book_id for m in matches[:limit]]).values_list('pk', 'isbn'))
        # Print how many results there are in total.
        self.stdout.write(f'{len(matches)} result(s) for "{query}":')
        # Go through the results up to the limit, numbering them from one.
        for rank, match in enumerate(matches[:limit], start=1):
            # Print one line per result.
            self.stdout.write(
                # Its rank, its tier name and its score to three decimal places, lined up in columns.
                f'{rank:>3}. {search.TIER_NAMES[match.tier]:<13} {match.score:.3f}  '
                # Then its title and, in square brackets, its ISBN.
                f'{match.title}  [{isbns[match.book_id]}]'
            )
        # If some results didn't fit under the limit,
        if len(matches) > limit:
            # say how many were left out and how to see them.
            self.stdout.write(f'... and {len(matches) - limit} more (use --limit to see them).')
