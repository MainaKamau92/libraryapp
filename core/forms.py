from django.forms.renderers import TemplatesSetting


class FormRenderer(TemplatesSetting):
    """Render fields as label, input, help text, errors (Django puts help text first)."""

    field_template_name = 'forms/field.html'
