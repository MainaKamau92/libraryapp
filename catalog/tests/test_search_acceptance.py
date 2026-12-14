"""Acceptance tests for ranked search, run against the 500 sample books.

These cases are held out: they were written before the ranking was tuned,
and tuning used a separate set of searches. Don't change the ranking
settings just to make one of these pass.

They depend on catalog/fixtures/sample_books.json, so editing that fixture
may require updating the cases below.
"""
from django.test import TestCase

from catalog.models import Book
from catalog.search import search

# (query, ISBN-13 of the edition that must come first)
EXACT_ISBN_CASES = [
    ('9780141439518', '9780141439518'),       # ISBN-13 as stored
    ('978-0-14-143951-8', '9780141439518'),   # hyphenated ISBN-13
    ('0141439513', '9780141439518'),          # equivalent ISBN-10
    ('0-14-143951-3', '9780141439518'),       # hyphenated ISBN-10
    (' 978 0 451 52493 5 ', '9780451524935'),  # spaces around and inside
    ('9780385474542', '9780385474542'),
]

# Titles typed exactly as stored (any letter case). Every edition with that
# title must come before any near match.
EXACT_TITLE_CASES = [
    'Pride and Prejudice',
    'things fall apart',
    'Dune',
    'MACBETH',
    'Hamlet',
    'The Odyssey',
]

# (misspelled query, stored title of the intended book). Any edition with that
# title in the top three counts.
MISSPELLING_CASES = [
    ('Frankenstien', 'Frankenstein'),
    ('Draculla', 'Dracula'),
    ('Mobey Dick', 'Moby-Dick'),
    ('To Kill a Mockinbird', 'To Kill a Mockingbird'),
    ('Catcher in the Ry', 'The Catcher in the Rye'),
    ('Brave Nu World', 'Brave New World'),
    ('Animal Farn', 'Animal Farm'),
    ('Lord of the Flys', 'Lord of the Flies'),
    ('Crime and Punishmnet', 'Crime and Punishment'),
    ('Les Miserables', 'Les Misérables'),
    ('The Grate Gatsby', 'The Great Gatsby'),
    ('Farenheit 451', 'Fahrenheit 451'),
    ('Jane Eyer', 'Jane Eyre'),
    ('Ann of Green Gables', 'Anne of Green Gables'),
    ('Thngs Fall Apart', 'Things Fall Apart'),
    ('Wuthring Heights', 'Wuthering Heights'),
    ('Harry Poter and the Chamber of Secrets', 'Harry Potter and the Chamber of Secrets'),
    ('The Pictur of Dorian Grey', 'The Picture of Dorian Gray'),
    ('Of Mise and Men', 'Of Mice and Men'),
    ('A Christmass Carol', 'A Christmas Carol'),
    ('Midlemarch', 'Middlemarch'),
    ('Siddharta', 'Siddhartha'),
    ('Americana', 'Americanah'),
    ('Neuromancr', 'Neuromancer'),
    ('Romeo and Juliette', 'Romeo and Juliet'),
    ('Rebbeca', 'Rebecca'),
    ('Persuassion', 'Persuasion'),
    ('Treasure Iland', 'Treasure Island'),
    ('Litle Women', 'Little Women'),
    ('War and Piece', 'War and Peace'),
]


class SampleCatalogueSearchTests(TestCase):
    fixtures = ['sample_books']

    def titles_for(self, query):
        titles = dict(Book.objects.values_list('pk', 'title'))
        return [titles[match.book_id] for match in search(query)]

    def test_exact_isbn_returns_matching_edition_first(self):
        for query, isbn in EXACT_ISBN_CASES:
            with self.subTest(query=query):
                matches = search(query)
                self.assertTrue(matches, 'no results')
                first = Book.objects.get(pk=matches[0].book_id)
                self.assertEqual(first.isbn, isbn)

    def test_exact_title_puts_all_editions_ahead_of_near_matches(self):
        for query in EXACT_TITLE_CASES:
            with self.subTest(query=query):
                stored_title = Book.objects.filter(title__iexact=query).values_list('title', flat=True).first()
                self.assertIsNotNone(stored_title, 'case refers to a title not in the sample data')
                editions = Book.objects.filter(title=stored_title).count()

                titles = self.titles_for(query)
                self.assertEqual(titles[:editions], [stored_title] * editions)
                self.assertNotIn(stored_title, titles[editions:])

    def test_exact_title_cases_have_near_matches_to_rank_against(self):
        # Guards the test above: most cases must actually have near matches
        # below the exact editions, or the ordering check proves little.
        with_near_matches = 0
        for query in EXACT_TITLE_CASES:
            stored_title = Book.objects.filter(title__iexact=query).values_list('title', flat=True).first()
            titles = self.titles_for(query)
            if any(title != stored_title for title in titles):
                with_near_matches += 1
        self.assertGreaterEqual(with_near_matches, len(EXACT_TITLE_CASES) - 1)

    def test_misspelled_title_returns_intended_book_in_top_three(self):
        for query, intended in MISSPELLING_CASES:
            with self.subTest(query=query):
                self.assertTrue(Book.objects.filter(title=intended).exists(), 'intended title not in sample data')
                self.assertIn(intended, self.titles_for(query)[:3])
