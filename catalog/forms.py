from django import forms

from .models import Book
from .validators import to_isbn13


class BookForm(forms.ModelForm):
    class Meta:
        model = Book
        fields = ['isbn', 'title', 'author', 'description', 'publication_year', 'copies']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Leave room for hyphens and spaces; clean_isbn() normalises the value
        # before the model's own ISBN-13 validation runs.
        isbn = self.fields['isbn']
        isbn.max_length = None
        isbn.validators = []
        isbn.widget.attrs['maxlength'] = 20

    def clean_isbn(self):
        return to_isbn13(self.cleaned_data['isbn'])

    def clean_copies(self):
        copies = self.cleaned_data['copies']
        if self.instance.pk:
            on_loan = self.instance.copies_on_loan()
            if copies is not None and copies < on_loan:
                raise forms.ValidationError(
                    f'{on_loan} copies are on loan, so the library must hold at least {on_loan}.'
                )
        return copies
