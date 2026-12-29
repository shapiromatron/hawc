from typing import ClassVar

from django.core.exceptions import ValidationError
from rest_framework import serializers

from .. import validators
from ..clean import sanitize_html


class RichTextField(serializers.CharField):
    """
    The API equivalent of `QuillField`: cleans HTML and validates links.

    HTML is also cleaned on read, for values saved without being cleaned.
    """

    def to_internal_value(self, data):
        value = sanitize_html.clean_html(super().to_internal_value(data))
        if not value and not self.allow_blank:
            self.fail("blank")
        try:
            validators.validate_hyperlinks(value)
        except ValidationError as err:
            raise serializers.ValidationError(err.messages) from err
        return value

    def to_representation(self, value):
        return sanitize_html.clean_html(super().to_representation(value))


class RichTextMixin:
    """
    ModelSerializer mixin; model fields named in `rich_text_fields` use `RichTextField`.
    """

    rich_text_fields: ClassVar[tuple[str, ...]]

    def build_standard_field(self, field_name, model_field):
        field_class, field_kwargs = super().build_standard_field(field_name, model_field)
        if field_name in self.rich_text_fields:
            field_class = RichTextField
        return field_class, field_kwargs
