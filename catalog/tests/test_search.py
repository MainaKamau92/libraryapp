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


class RankingTests(TestCase):
    def setUp(self):
        self.exact_1 = make_book(isbn='9780141439518', title='Pride and Prejudice', author='A')
        self.exact_2 = make_book(isbn='9780306406157', title='pride and  prejudice', author='A')
        self.near = make_book(isbn='9780000000002', title='Pride and Prejudice: Illustrated Edition', author='A')
        self.other = make_book(isbn='9780451524935', title='1984', author='B')

    def ids(self, query):
        return [match.book_id for match in search.search(query)]

    def test_empty_query_returns_nothing(self):
        self.assertEqual(search.search('   '), [])

    def test_exact_isbn_comes_first_even_when_another_title_is_exact(self):
        Book.objects.filter(pk=self.other.pk).update(title='9780141439518')
        self.assertEqual(self.ids('9780141439518')[0], self.exact_1.pk)

    def test_exact_title_tier_is_case_and_space_insensitive_and_comes_first(self):
        matches = search.search('PRIDE AND PREJUDICE')
        self.assertEqual([m.tier for m in matches[:2]], [search.EXACT_TITLE] * 2)
        self.assertEqual({m.book_id for m in matches[:2]}, {self.exact_1.pk, self.exact_2.pk})
        self.assertEqual(matches[2].book_id, self.near.pk)
        self.assertEqual(matches[2].tier, search.SIMILAR_TITLE)

    def test_ties_are_broken_by_title_then_order_added(self):
        twin = make_book(isbn='9780385474542', title='Pride and Prejudice', author='C')
        ids = self.ids('Pride and Prejudice')
        exact = [i for i in ids if i in {self.exact_1.pk, self.exact_2.pk, twin.pk}]
        self.assertEqual(exact, sorted(exact))

    def test_unrelated_titles_are_left_out(self):
        self.assertNotIn(self.other.pk, self.ids('Pride and Prejudice'))

    def test_misspelling_finds_the_title(self):
        self.assertIn(self.exact_1.pk, self.ids('pride and prejudise')[:3])

    def test_every_match_is_returned(self):
        for i in range(120):
            make_book(isbn=f'979{i:010d}', title=f'Pride and Prejudice {i:03d}', author='A')
        self.assertEqual(len(search.search('Pride and Prejudice')), 123)

    def test_long_queries_are_cut_before_scoring(self):
        long_query = 'pride and prejudice ' + 'x' * 5000
        with self.assertNumQueries(1):
            matches = search.search(long_query)
        self.assertEqual(matches, search.search(long_query[: search.MAX_QUERY_LENGTH]))

    def test_exact_title_matches_decomposed_accents(self):
        book = make_book(isbn='9781111111113', title='Les Misérables', author='Victor Hugo')
        matches = search.search('Les Mise\u0301rables')
        self.assertEqual((matches[0].book_id, matches[0].tier), (book.pk, search.EXACT_TITLE))

    def test_non_latin_titles_can_be_found_by_similar_search(self):
        book = make_book(isbn='9785170000003', title='Мастер и Маргарита', author='Булгаков')
        self.assertIn(book.pk, self.ids('Мастер и Маргарта'))

    def test_ranked_books_keeps_ranking_order_and_availability(self):
        books = list(search.ranked_books('Pride and Prejudice'))
        self.assertEqual([b.pk for b in books], self.ids('Pride and Prejudice'))
        self.assertTrue(all(hasattr(b, 'available') for b in books))

    def test_ranked_books_with_no_matches_is_empty(self):
        self.assertFalse(search.ranked_books('zzzzzzzz').exists())


class SearchPageTests(TestCase):
    url = reverse('catalog:book_list')

    def setUp(self):
        self.book = make_book(isbn='9780141439518', title='Pride and Prejudice', author='Jane Austen')
        make_book(isbn='9780451524935', title='1984', author='George Orwell')

    def test_book_list_has_a_search_box(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'name="q"')
        self.assertContains(response, 'maxlength="100"')
        self.assertContains(response, '2 titles in the catalogue')

    def test_search_shows_ranked_results_and_count(self):
        response = self.client.get(self.url, {'q': 'pride and prejudise'})
        self.assertEqual([b.pk for b in response.context['book_list']], [self.book.pk])
        self.assertContains(response, '1 result for “pride and prejudise”')
        self.assertContains(response, 'value="pride and prejudise"')
        self.assertNotContains(response, '1984')

    def test_isbn_search(self):
        response = self.client.get(self.url, {'q': '0-14-143951-3'})
        self.assertEqual(response.context['book_list'][0].pk, self.book.pk)

    def test_no_matches_message(self):
        response = self.client.get(self.url, {'q': 'zzzzzzzz'})
        self.assertContains(response, 'No books match “zzzzzzzz”')
        self.assertContains(response, 'Show all books')
        self.assertNotContains(response, 'No books yet')

    def test_blank_query_shows_the_whole_catalogue(self):
        response = self.client.get(self.url, {'q': '   '})
        self.assertEqual(len(response.context['book_list']), 2)
        self.assertContains(response, '2 titles in the catalogue')

    def test_query_is_escaped(self):
        response = self.client.get(self.url, {'q': '<script>alert(1)</script>'})
        self.assertNotContains(response, '<script>alert(1)</script>')

    def test_pagination_links_keep_the_query(self):
        for i in range(25):
            make_book(isbn=f'979{i:010d}', title=f'Pride and Prejudice {i:02d}', author='A')
        response = self.client.get(self.url, {'q': 'Pride and Prejudice'})
        self.assertTrue(response.context['is_paginated'])
        self.assertContains(response, '?q=Pride+and+Prejudice&amp;page=2')

        page_2 = self.client.get(self.url, {'q': 'Pride and Prejudice', 'page': 2})
        page_1_ids = {b.pk for b in response.context['book_list']}
        page_2_ids = {b.pk for b in page_2.context['book_list']}
        self.assertFalse(page_1_ids & page_2_ids)

    def test_loan_list_pagination_is_unchanged(self):
        book = make_book(isbn='9780306406157', title='Popular', author='A', copies=60)
        with self.settings(LIBRARY_MAX_ACTIVE_LOANS=100):
            for i in range(51):
                borrow_book(book, make_visitor(f'v{i}'))
        self.client.force_login(make_librarian())
        response = self.client.get(reverse('catalog:loan_list'))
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
