import pytest
from rest_framework import serializers

from hawc.apps.common.api.fields import RichTextField

UNSAFE = '<p>text<img src=x onerror="alert(1)"></p>'
SAFE = "<p>text</p>"
BAD_LINK = '<a href="https://not-allowed.example.com">link</a>'


class TestRichTextField:
    def test_write(self):
        assert RichTextField().run_validation(UNSAFE) == SAFE

    def test_read(self):
        assert RichTextField().to_representation(UNSAFE) == SAFE

    def test_invalid_link(self):
        with pytest.raises(serializers.ValidationError, match="Invalid hyperlinks"):
            RichTextField().run_validation(BAD_LINK)

    def test_blank_after_cleaning(self):
        script = "<script>alert(1)</script>"
        assert RichTextField(allow_blank=True).run_validation(script) == ""
        with pytest.raises(serializers.ValidationError, match="may not be blank"):
            RichTextField().run_validation(script)
