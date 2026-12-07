from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from catalog.validators import (
    is_valid_isbn10,
    is_valid_isbn13,
    isbn10_to_isbn13,
    normalize_isbn,
    to_isbn13,
    validate_isbn13,
)


class IsbnValidatorTests(SimpleTestCase):
    def test_normalize_strips_separators_and_uppercases(self):
        self.assertEqual(normalize_isbn(' 0-8044-2957-x '), '080442957X')
        self.assertEqual(normalize_isbn('978 0 14 143951 8'), '9780141439518')

    def test_valid_isbn13(self):
        self.assertTrue(is_valid_isbn13('9780141439518'))

    def test_invalid_isbn13_checksum(self):
        self.assertFalse(is_valid_isbn13('9780141439519'))

    def test_isbn13_wrong_length(self):
        self.assertFalse(is_valid_isbn13('978014143951'))

    def test_valid_isbn10_including_x_check_digit(self):
        self.assertTrue(is_valid_isbn10('0141439513'))
        self.assertTrue(is_valid_isbn10('080442957X'))

    def test_invalid_isbn10(self):
        self.assertFalse(is_valid_isbn10('0141439514'))
        self.assertFalse(is_valid_isbn10('X141439513'))

    def test_isbn10_to_isbn13(self):
        self.assertEqual(isbn10_to_isbn13('0141439513'), '9780141439518')

    def test_to_isbn13_accepts_either_format(self):
        self.assertEqual(to_isbn13('978-0-14-143951-8'), '9780141439518')
        self.assertEqual(to_isbn13('0-14-143951-3'), '9780141439518')

    def test_to_isbn13_rejects_garbage(self):
        with self.assertRaises(ValidationError):
            to_isbn13('not an isbn')
        with self.assertRaises(ValidationError):
            to_isbn13('9780141439519')

    def test_validate_isbn13_rejects_isbn10(self):
        with self.assertRaises(ValidationError):
            validate_isbn13('0141439513')
