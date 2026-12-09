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
# Regular expressions, used to pull the words out of a piece of text.
import re
# Unicode tools, used to strip accents and compare accented letters reliably.
import unicodedata
# Dataclass gives us a small, read-only record type for each search match.
from dataclasses import dataclass
# SequenceMatcher measures how similar two strings are, from 0 to 1.
from difflib import SequenceMatcher

# Case and When let the database sort rows in the order we choose; IntegerField types that sort value.
from django.db.models import Case, IntegerField, When

# The Book model we are searching.
from .models import Book
# The ISBN helpers the book form already uses, reused here instead of rewritten.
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

# Tier one, the best kind of match: the query is the book's ISBN.
EXACT_ISBN = 1
# Tier two: the query is the book's full title.
EXACT_TITLE = 2
# Tier three: the title is close enough to the query, for example a misspelling.
SIMILAR_TITLE = 3

# Readable names for each tier, printed by the tuning command.
TIER_NAMES = {
    # Name for tier one.
    EXACT_ISBN: 'exact ISBN',
    # Name for tier two.
    EXACT_TITLE: 'exact title',
    # Name for tier three.
    SIMILAR_TITLE: 'similar title',
}


# Frozen means a match can't be changed after it's created.
@dataclass(frozen=True)
# One search result: which book, its title, which tier it landed in, and its score.
class Match:
    # The book's primary key, so we can fetch the full book later.
    book_id: int
    # The book's stored title, used for tie-breaking.
    title: str
    # Which tier the book matched in: 1, 2 or 3.
    tier: int
    # How good the match is, from 0 to 1; exact matches get 1.
    score: float

    # A property, so it reads like a field: match.sort_key.
    @property
    # The value results are sorted by.
    def sort_key(self):
        # Lowest tier first, then highest score, then title, then the order the book was added.
        return (self.tier, -self.score, title_key(self.title), self.book_id)


# --------------------------------------------------------------------- matching

# Turns text into a plain form so that small differences don't matter.
def fold(text):
    """Lower-case, strip accents and punctuation, and collapse spaces."""
    # Split each accented letter into its base letter plus a separate accent mark.
    text = unicodedata.normalize('NFKD', text)
    # Drop the accent marks, then lower-case everything.
    text = ''.join(ch for ch in text if not unicodedata.combining(ch)).casefold()
    # Keep only runs of letters and digits, in any script, joined by single spaces.
    return ' '.join(re.findall(r'[^\W_]+', text))


# Picks out the words worth matching from text that has already been folded.
def significant_words(folded):
    # Split the text into words on whitespace.
    words = folded.split()
    # Drop the common words, but if that leaves nothing, keep them all.
    return [w for w in words if w not in IGNORED_WORDS] or words


# How similar two strings are, from 0 for nothing in common to 1 for identical.
def ratio(a, b):
    # Let the standard library's SequenceMatcher do the comparison.
    return SequenceMatcher(None, a, b).ratio()


# Scores how well a title matches a query, combining two measurements.
def title_similarity(query, title):
    """Score from 0 to 1 for how closely ``title`` matches ``query``."""
    # Fold both the query and the title so case, accents and punctuation don't count.
    folded_query, folded_title = fold(query), fold(title)
    # If either has no letters or digits left, there is nothing to compare.
    if not folded_query or not folded_title:
        # So the score is zero.
        return 0.0

    # Measurement one: compare the whole query with the whole title.
    whole = ratio(folded_query, folded_title)

    # Take the meaningful words from the query.
    query_words = significant_words(folded_query)
    # And the meaningful words from the title.
    title_words = significant_words(folded_title)
    # Measurement two: for each query word find its closest title word, then average those scores.
    word = sum(max(ratio(q, t) for t in title_words) for q in query_words) / len(query_words)

    # Blend the two measurements using the tuning weight.
    return WHOLE_TITLE_WEIGHT * whole + (1 - WHOLE_TITLE_WEIGHT) * word


# Works out whether the query is an ISBN, and if so which one.
def query_isbn(query):
    """The ISBN-13 the query refers to, or None if it isn't a valid ISBN."""
    # Remove hyphens and spaces, and upper-case a trailing x.
    isbn = normalize_isbn(query)
    # If it's a valid thirteen-digit ISBN,
    if is_valid_isbn13(isbn):
        # use it as it is, because that's how we store ISBNs.
        return isbn
    # If it's a valid ten-digit ISBN,
    if is_valid_isbn10(isbn):
        # convert it to the thirteen-digit form.
        return isbn10_to_isbn13(isbn)
    # Otherwise the query isn't an ISBN.
    return None


# Builds the value used to decide whether a query is exactly a book's title.
def title_key(text):
    """Key for exact-title comparison: the full title, ignoring case and extra spaces.

    NFC normalisation makes accented letters typed in decomposed form (as some
    keyboards and pasted text produce) equal to the stored precomposed form.
    """
    # Standardise accented letters, squash extra spaces to one, and lower-case it.
    return ' '.join(unicodedata.normalize('NFC', text).split()).casefold()


# ----------------------------------------------------------------------- search

# The search itself: puts every matching book in a tier and sorts them.
def search(query):
    """Rank books for ``query``. Returns a list of Match, best first."""
    # Trim spaces, cut the query to the maximum length, then trim again.
    query = query.strip()[:MAX_QUERY_LENGTH].strip()
    # If nothing is left,
    if not query:
        # there are no results.
        return []

    # Work out the ISBN once, before the loop; it's None if the query isn't one.
    isbn = query_isbn(query)
    # Work out the exact-title key once, before the loop.
    key = title_key(query)

    # Matching books are collected here.
    matches = []
    # Go through every book, fetching only its id, title and ISBN, in one query.
    for book_id, title, book_isbn in Book.objects.values_list('pk', 'title', 'isbn'):
        # If the query is an ISBN and it's this book's ISBN,
        if isbn and book_isbn == isbn:
            # this is an exact ISBN match, with a perfect score.
            matches.append(Match(book_id, title, EXACT_ISBN, 1.0))
        # Otherwise, if the query is exactly this book's title,
        elif title_key(title) == key:
            # this is an exact title match, with a perfect score.
            matches.append(Match(book_id, title, EXACT_TITLE, 1.0))
        # Otherwise, check how similar the title is.
        else:
            # Score this title against the query.
            score = title_similarity(query, title)
            # If the score clears the cutoff,
            if score >= MIN_SIMILARITY:
                # this is a similar-title match, with its score.
                matches.append(Match(book_id, title, SIMILAR_TITLE, score))

    # Sort the matches: best tier, then best score, then the tie-breakers.
    matches.sort(key=lambda match: match.sort_key)
    # Hand back the ranked list.
    return matches


# Turns the ranked list into a normal Django queryset the page can use.
def ranked_books(query):
    """Books matching ``query`` with availability, in ranked order."""
    # Run the search and keep just the book ids, in ranked order.
    ids = [match.book_id for match in search(query)]
    # If nothing matched,
    if not ids:
        # return an empty queryset, so the page shows its no-matches message.
        return Book.objects.none()
    # Tell the database each book's position: first id is 0, second is 1, and so on.
    order = Case(*[When(pk=pk, then=position) for position, pk in enumerate(ids)], output_field=IntegerField())
    # Fetch those books with their availability counts, sorted by that position.
    return Book.objects.with_availability().filter(pk__in=ids).order_by(order)
