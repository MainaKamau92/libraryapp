from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from catalog import search
from catalog.models import Book
from catalog.services import borrow_book

from .test_books import make_book, make_librarian
from .test_loans import make_visitor


class HelperTests(TestCase):
    def test_fold_ignores_case_accents_and_punctuation(self):
        self.assertEqual(search.fold('  Les Misérables: Tome I! '), 'les miserables tome i')

    def test_fold_keeps_letters_from_any_script(self):
        self.assertEqual(search.fold('Мастер и Маргарита'), 'мастер и маргарита')
        self.assertEqual(search.fold('Ørsted_Æble'), 'ørsted æble')

    def test_query_isbn_accepts_isbn13_isbn10_and_separators(self):
        for query in ['9780141439518', '978-0-14-143951-8', '0141439513', '0 14 143951 3']:
            with self.subTest(query=query):
                self.assertEqual(search.query_isbn(query), '9780141439518')

    def test_query_isbn_rejects_titles_and_bad_check_digits(self):
        for query in ['1984', 'Dune', '9780141439519', '']:
            with self.subTest(query=query):
                self.assertIsNone(search.query_isbn(query))

    def test_title_key_ignores_case_and_extra_spaces_only(self):
        self.assertEqual(search.title_key('  the   Odyssey '), search.title_key('The Odyssey'))
        self.assertNotEqual(search.title_key('Hamlet: Third Series'), search.title_key('Hamlet'))

    def test_similarity_prefers_closer_titles(self):
        self.assertGreater(
            search.title_similarity('Hmlet', 'Hamlet'),
            search.title_similarity('Hmlet', 'Harlot'),
        )

    def test_queries_of_only_common_words_still_score(self):
        self.assertGreater(search.title_similarity('the', 'The'), 0)


# Tests for how search() and ranked_books() tier, score, and order matching books.
class RankingTests(TestCase):
    # Runs before each test in this class to populate a small set of test books.
    def setUp(self):
        # First exact-title book with normal capitalisation and spacing.
        self.exact_1 = make_book(isbn='9780141439518', title='Pride and Prejudice', author='A')
        # Second exact-title book with lowercase letters and an extra space.
        self.exact_2 = make_book(isbn='9780306406157', title='pride and  prejudice', author='A')
        # A longer edition that should only match in the similar-title tier.
        self.near = make_book(isbn='9780000000002', title='Pride and Prejudice: Illustrated Edition', author='A')
        # An unrelated book that should be excluded from Pride and Prejudice searches.
        self.other = make_book(isbn='9780451524935', title='1984', author='B')

    # Helper that runs search() and returns just the matching book IDs in ranked order.
    def ids(self, query):
        # Extract each Match's book_id into a list.
        return [match.book_id for match in search.search(query)]

    # Checks that a query containing only spaces returns no matches.
    def test_empty_query_returns_nothing(self):
        # Searching whitespace should give an empty list.
        self.assertEqual(search.search('   '), [])

    # Checks that an exact ISBN match beats an exact title match.
    def test_exact_isbn_comes_first_even_when_another_title_is_exact(self):
        # Rename the unrelated book so its title equals exact_1's ISBN.
        Book.objects.filter(pk=self.other.pk).update(title='9780141439518')
        # Confirm exact_1 still ranks first because tier 1 (ISBN) beats tier 2 (title).
        self.assertEqual(self.ids('9780141439518')[0], self.exact_1.pk)

    # Checks that exact title matching ignores case and extra spaces and outranks near matches.
    def test_exact_title_tier_is_case_and_space_insensitive_and_comes_first(self):
        # Search using all uppercase letters.
        matches = search.search('PRIDE AND PREJUDICE')
        # Both exact matches should be first and marked as tier 2 (exact title).
        self.assertEqual([m.tier for m in matches[:2]], [search.EXACT_TITLE] * 2)
        # Confirm those top two results are exact_1 and exact_2.
        self.assertEqual({m.book_id for m in matches[:2]}, {self.exact_1.pk, self.exact_2.pk})
        # Confirm the illustrated edition comes third.
        self.assertEqual(matches[2].book_id, self.near.pk)
        # Confirm that third result landed in tier 3 (similar title).
        self.assertEqual(matches[2].tier, search.SIMILAR_TITLE)

    # Checks that tied books keep a stable order by normalised title then creation order (ID).
    def test_ties_are_broken_by_title_then_order_added(self):
        # Add a third book with the same title so three books tie in tier 2.
        twin = make_book(isbn='9780385474542', title='Pride and Prejudice', author='C')
        # Run the search and collect the ranked IDs.
        ids = self.ids('Pride and Prejudice')
        # Keep only the three tied books in the order search() returned them.
        exact = [i for i in ids if i in {self.exact_1.pk, self.exact_2.pk, twin.pk}]
        # Confirm they appear in ascending primary-key (order added) order.
        self.assertEqual(exact, sorted(exact))

    # Checks that titles below the similarity cutoff are not returned.
    def test_unrelated_titles_are_left_out(self):
        # Confirm "1984" does not appear when searching for "Pride and Prejudice".
        self.assertNotIn(self.other.pk, self.ids('Pride and Prejudice'))

    # Checks that a common misspelling still ranks the intended book near the top.
    def test_misspelling_finds_the_title(self):
        # Confirm exact_1 appears in the top three results for "pride and prejudise".
        self.assertIn(self.exact_1.pk, self.ids('pride and prejudise')[:3])

    # Checks that search() does not truncate results at an arbitrary cap.
    def test_every_match_is_returned(self):
        # Create 120 more books whose titles start with "Pride and Prejudice".
        for i in range(120):
            # Insert each book with a unique placeholder ISBN and numbered title.
            make_book(isbn=f'979{i:010d}', title=f'Pride and Prejudice {i:03d}', author='A')
        # Confirm all 123 matching books (the 3 from setUp plus the 120 added) are returned.
        self.assertEqual(len(search.search('Pride and Prejudice')), 123)

    # Checks that overly long queries are trimmed to MAX_QUERY_LENGTH before scoring.
    def test_long_queries_are_cut_before_scoring(self):
        # Build a query over 5,000 characters long.
        long_query = 'pride and prejudice ' + 'x' * 5000
        # Verify scoring still runs in a single database query.
        with self.assertNumQueries(1):
            # Run the search on the very long query.
            matches = search.search(long_query)
        # Confirm the results are identical to searching just the first MAX_QUERY_LENGTH characters.
        self.assertEqual(matches, search.search(long_query[: search.MAX_QUERY_LENGTH]))

    # Checks that accented characters in decomposed Unicode form still match exact titles.
    def test_exact_title_matches_decomposed_accents(self):
        # Store the book with a precomposed "é" character.
        book = make_book(isbn='9781111111113', title='Les Misérables', author='Victor Hugo')
        # Search using "e" followed by a separate combining acute accent (\u0301).
        matches = search.search('Les Mise\u0301rables')
        # Confirm it matches as an exact title (tier 2) rather than falling back to similar title.
        self.assertEqual((matches[0].book_id, matches[0].tier), (book.pk, search.EXACT_TITLE))

    # Checks that folding preserves non-Latin alphabets like Cyrillic for fuzzy matching.
    def test_non_latin_titles_can_be_found_by_similar_search(self):
        # Add a Russian-title book to the catalogue.
        book = make_book(isbn='9785170000003', title='Мастер и Маргарита', author='Булгаков')
        # Search with a one-letter typo and confirm the book is still found.
        self.assertIn(book.pk, self.ids('Мастер и Маргарта'))

    # Checks that ranked_books() preserves the search order and includes availability counts.
    def test_ranked_books_keeps_ranking_order_and_availability(self):
        # Evaluate the queryset returned by ranked_books().
        books = list(search.ranked_books('Pride and Prejudice'))
        # Confirm the Book objects come back in the exact same ID order as search().
        self.assertEqual([b.pk for b in books], self.ids('Pride and Prejudice'))
        # Confirm every book has the annotated "available" attribute for the template badges.
        self.assertTrue(all(hasattr(b, 'available') for b in books))

    # Checks that ranked_books() returns an empty queryset when nothing matches.
    def test_ranked_books_with_no_matches_is_empty(self):
        # Confirm .exists() is False for a nonsense query.
        self.assertFalse(search.ranked_books('zzzzzzzz').exists())


# Integration tests for searching, empty states, escaping, and pagination on the Books page.
class SearchPageTests(TestCase):
    # Resolve the /books/ URL once for all tests in this class.
    url = reverse('catalog:book_list')

    # Runs before each test to seed two distinct books in the catalogue.
    def setUp(self):
        # Store Pride and Prejudice so tests can assert against its primary key.
        self.book = make_book(isbn='9780141439518', title='Pride and Prejudice', author='Jane Austen')
        # Add a second unrelated book to confirm filtering excludes non-matches.
        make_book(isbn='9780451524935', title='1984', author='George Orwell')

    # Checks that the Books page renders the search input and total catalogue count.
    def test_book_list_has_a_search_box(self):
        # Load the Books page without a query.
        response = self.client.get(self.url)
        # Confirm the search input uses the "q" parameter name.
        self.assertContains(response, 'name="q"')
        # Confirm the input enforces the 100-character limit in the browser.
        self.assertContains(response, 'maxlength="100"')
        # Confirm the heading shows the total number of titles in the catalogue.
        self.assertContains(response, '2 titles in the catalogue')

    # Checks that a misspelled search filters the list, shows the count, and keeps the query in the box.
    def test_search_shows_ranked_results_and_count(self):
        # Submit a misspelled search via ?q=.
        response = self.client.get(self.url, {'q': 'pride and prejudise'})
        # Confirm only Pride and Prejudice is in the rendered book list.
        self.assertEqual([b.pk for b in response.context['book_list']], [self.book.pk])
        # Confirm the results heading reports the match count and query.
        self.assertContains(response, '1 result for “pride and prejudise”')
        # Confirm the search input stays filled with what the user searched.
        self.assertContains(response, 'value="pride and prejudise"')
        # Confirm the unrelated book is not shown on the page.
        self.assertNotContains(response, '1984')

    # Checks that typing a hyphenated ISBN-10 into the search box finds the book.
    def test_isbn_search(self):
        # Search using Pride and Prejudice's hyphenated ISBN-10.
        response = self.client.get(self.url, {'q': '0-14-143951-3'})
        # Confirm Pride and Prejudice is the first result.
        self.assertEqual(response.context['book_list'][0].pk, self.book.pk)

    # Checks that an unmatched search shows the no-matches panel instead of the empty-catalogue message.
    def test_no_matches_message(self):
        # Search for text that matches no books.
        response = self.client.get(self.url, {'q': 'zzzzzzzz'})
        # Confirm the page says no books match the query.
        self.assertContains(response, 'No books match “zzzzzzzz”')
        # Confirm there is a link to clear the search and show all books.
        self.assertContains(response, 'Show all books')
        # Confirm it does not mistakenly say the catalogue itself is empty.
        self.assertNotContains(response, 'No books yet')

    # Checks that a whitespace-only query behaves the same as no query at all.
    def test_blank_query_shows_the_whole_catalogue(self):
        # Request the Books page with only spaces in ?q=.
        response = self.client.get(self.url, {'q': '   '})
        # Confirm both books in the catalogue are returned.
        self.assertEqual(len(response.context['book_list']), 2)
        # Confirm the default catalogue count heading is displayed.
        self.assertContains(response, '2 titles in the catalogue')

    # Checks that HTML/script characters in the query are escaped to prevent XSS.
    def test_query_is_escaped(self):
        # Pass a script tag as the search query.
        response = self.client.get(self.url, {'q': '<script>alert(1)</script>'})
        # Confirm the raw script tag is not rendered unescaped in the response.
        self.assertNotContains(response, '<script>alert(1)</script>')

    # Checks that moving to page 2 of search results keeps the search query and shows different books.
    def test_pagination_links_keep_the_query(self):
        # Add 25 more matching books so results span more than one page of 20.
        for i in range(25):
            # Insert each matching book with a unique ISBN and title.
            make_book(isbn=f'979{i:010d}', title=f'Pride and Prejudice {i:02d}', author='A')
        # Request page 1 of results for "Pride and Prejudice".
        response = self.client.get(self.url, {'q': 'Pride and Prejudice'})
        # Confirm the results are paginated.
        self.assertTrue(response.context['is_paginated'])
        # Confirm the Next link preserves the q parameter alongside page=2.
        self.assertContains(response, '?q=Pride+and+Prejudice&amp;page=2')

        # Request page 2 with the same query.
        page_2 = self.client.get(self.url, {'q': 'Pride and Prejudice', 'page': 2})
        # Collect the book IDs shown on page 1.
        page_1_ids = {b.pk for b in response.context['book_list']}
        # Collect the book IDs shown on page 2.
        page_2_ids = {b.pk for b in page_2.context['book_list']}
        # Confirm no book appears on both page 1 and page 2.
        self.assertFalse(page_1_ids & page_2_ids)

    # Checks that updating the shared pagination template did not break the librarians' All loans page.
    def test_loan_list_pagination_is_unchanged(self):
        # Create a book with enough copies to exceed the 50-loans-per-page limit.
        book = make_book(isbn='9780306406157', title='Popular', author='A', copies=60)
        # Temporarily raise the loan limit so we can seed 51 active loans.
        with self.settings(LIBRARY_MAX_ACTIVE_LOANS=100):
            # Create 51 active loans across 51 visitors.
            for i in range(51):
                # Lend one copy to each visitor.
                borrow_book(book, make_visitor(f'v{i}'))
        # Log in as a librarian, since only librarians can view All loans.
        self.client.force_login(make_librarian())
        # Request page 1 of the All loans list.
        response = self.client.get(reverse('catalog:loan_list'))
        # Confirm the Next link still points cleanly to ?page=2.
        self.assertContains(response, 'href="?page=2"')


class SearchBooksCommandTests(TestCase):
    def test_prints_ranked_results_with_tier_and_score(self):
        make_book(isbn='9780141439518', title='Hamlet', author='William Shakespeare')
        out = StringIO()
        call_command('search_books', 'Hmlet', stdout=out)
        output = out.getvalue()
        self.assertIn('Settings: WHOLE_TITLE_WEIGHT=', output)
        self.assertIn('similar title', output)
        self.assertIn('Hamlet  [9780141439518]', output)

    def test_limit_must_be_positive(self):
        from django.core.management import CommandError

        with self.assertRaises(CommandError):
            call_command('search_books', 'Hmlet', '--limit', '0', stdout=StringIO())

    def test_no_results(self):
        out = StringIO()
        call_command('search_books', 'zzzzzzzz', stdout=out)
        self.assertIn('No results for "zzzzzzzz".', out.getvalue())
