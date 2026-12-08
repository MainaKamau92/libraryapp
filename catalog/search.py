"""Ranked book search by ISBN or title.

Results come in three tiers, always in this order:

1. Exact ISBN: the query is a valid ISBN-13 or ISBN-10 (hyphens and spaces
   allowed) that matches a book's stored ISBN-13.
2. Exact title: the query equals a book's full stored title, ignoring letter
   case and extra spaces.
3. Similar title: a similarity score that tolerates misspellings, kept only
   above MIN_SIMILARITY and ordered best first.

Within a tier, ties are broken by title and then by the order books were
added, so results are stable from page to page.

The settings below only affect the third tier. To tune them, run
``python manage.py search_books "<query>"`` to see each result's tier and
score, adjust a setting, and repeat with the same sample searches.
"""
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

from django.db.models import Case, IntegerField, When

from .models import Book
from .validators import is_valid_isbn10, is_valid_isbn13, isbn10_to_isbn13, normalize_isbn

# --------------------------------------------------------------- tuning settings

# Share of a similar-title score that comes from comparing the whole query with
# the whole title (0 to 1). The rest comes from matching each query word to
# its closest word in the title.
WHOLE_TITLE_WEIGHT = 0.3

# Similar titles scoring below this (0 to 1) are left out of the results.
MIN_SIMILARITY = 0.65

# Words too common to tell titles apart. They are ignored when matching words,
# unless the query has no other words.
IGNORED_WORDS = frozenset({'a', 'an', 'and', 'of', 'the'})

# Longest query that is scored; anything beyond is ignored. Scoring time grows
# with query length, so this keeps one request from tying up the server.
MAX_QUERY_LENGTH = 100

# ------------------------------------------------------------------------ tiers

EXACT_ISBN = 1
EXACT_TITLE = 2
SIMILAR_TITLE = 3

TIER_NAMES = {
    EXACT_ISBN: 'exact ISBN',
    EXACT_TITLE: 'exact title',
    SIMILAR_TITLE: 'similar title',
}


@dataclass(frozen=True)
class Match:
    book_id: int
    title: str
    tier: int
    score: float

    @property
    def sort_key(self):
        return (self.tier, -self.score, title_key(self.title), self.book_id)


# --------------------------------------------------------------------- matching

def fold(text):
    """Lower-case, strip accents and punctuation, and collapse spaces."""
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(ch for ch in text if not unicodedata.combining(ch)).casefold()
    return ' '.join(re.findall(r'[^\W_]+', text))


def significant_words(folded):
    words = folded.split()
    return [w for w in words if w not in IGNORED_WORDS] or words


def ratio(a, b):
    return SequenceMatcher(None, a, b).ratio()


def title_similarity(query, title):
    """Score from 0 to 1 for how closely ``title`` matches ``query``."""
    folded_query, folded_title = fold(query), fold(title)
    if not folded_query or not folded_title:
        return 0.0

    whole = ratio(folded_query, folded_title)

    query_words = significant_words(folded_query)
    title_words = significant_words(folded_title)
    word = sum(max(ratio(q, t) for t in title_words) for q in query_words) / len(query_words)

    return WHOLE_TITLE_WEIGHT * whole + (1 - WHOLE_TITLE_WEIGHT) * word


def query_isbn(query):
    """The ISBN-13 the query refers to, or None if it isn't a valid ISBN."""
    isbn = normalize_isbn(query)
    if is_valid_isbn13(isbn):
        return isbn
    if is_valid_isbn10(isbn):
        return isbn10_to_isbn13(isbn)
    return None


def title_key(text):
    """Key for exact-title comparison: the full title, ignoring case and extra spaces.

    NFC normalisation makes accented letters typed in decomposed form (as some
    keyboards and pasted text produce) equal to the stored precomposed form.
    """
    return ' '.join(unicodedata.normalize('NFC', text).split()).casefold()


# ----------------------------------------------------------------------- search

def search(query):
    """Rank books for ``query``. Returns a list of Match, best first."""
    query = query.strip()[:MAX_QUERY_LENGTH].strip()
    if not query:
        return []

    isbn = query_isbn(query)
    key = title_key(query)

    matches = []
    for book_id, title, book_isbn in Book.objects.values_list('pk', 'title', 'isbn'):
        if isbn and book_isbn == isbn:
            matches.append(Match(book_id, title, EXACT_ISBN, 1.0))
        elif title_key(title) == key:
            matches.append(Match(book_id, title, EXACT_TITLE, 1.0))
        else:
            score = title_similarity(query, title)
            if score >= MIN_SIMILARITY:
                matches.append(Match(book_id, title, SIMILAR_TITLE, score))

    matches.sort(key=lambda match: match.sort_key)
    return matches


def ranked_books(query):
    """Books matching ``query`` with availability, in ranked order."""
    ids = [match.book_id for match in search(query)]
    if not ids:
        return Book.objects.none()
    order = Case(*[When(pk=pk, then=position) for position, pk in enumerate(ids)], output_field=IntegerField())
    return Book.objects.with_availability().filter(pk__in=ids).order_by(order)
