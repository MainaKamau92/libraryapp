"""ISBN helpers.

Books are stored with a normalised ISBN-13 (digits only). ISBN-10 input is
accepted in forms and converted to its ISBN-13 equivalent.
"""
import re

from django.core.exceptions import ValidationError

_NON_ISBN_CHARS = re.compile(r'[^0-9X]')


def normalize_isbn(value):
    """Strip hyphens, spaces and other separators; upper-case a trailing x."""
    return _NON_ISBN_CHARS.sub('', str(value).upper())


def is_valid_isbn10(value):
    if not re.fullmatch(r'\d{9}[\dX]', value):
        return False
    total = sum((10 - i) * int(ch) for i, ch in enumerate(value[:9]))
    total += 10 if value[9] == 'X' else int(value[9])
    return total % 11 == 0


def isbn13_check_digit(first_twelve):
    total = sum(int(ch) * (1 if i % 2 == 0 else 3) for i, ch in enumerate(first_twelve))
    return str((10 - total % 10) % 10)


def is_valid_isbn13(value):
    if not re.fullmatch(r'\d{13}', value):
        return False
    return isbn13_check_digit(value[:12]) == value[12]


def isbn10_to_isbn13(value):
    body = '978' + value[:9]
    return body + isbn13_check_digit(body)


def to_isbn13(value):
    """Return the normalised ISBN-13 for an ISBN-10 or ISBN-13, or raise ValidationError."""
    isbn = normalize_isbn(value)
    if is_valid_isbn13(isbn):
        return isbn
    if is_valid_isbn10(isbn):
        return isbn10_to_isbn13(isbn)
    raise ValidationError(
        'Enter a valid ISBN-10 or ISBN-13. Check the digits; hyphens and spaces are allowed.',
        code='invalid_isbn',
    )


def validate_isbn13(value):
    if not is_valid_isbn13(value):
        raise ValidationError('Enter a valid 13-digit ISBN.', code='invalid_isbn')
